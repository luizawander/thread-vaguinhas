from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from .config import AppConfig, TZ
from .filters import classify_level, detect_work_mode, extract_tech_tags, is_tech_job
from .models import BronzeProcessingStatus, Job, JobStatus, RawJob, ScanRun, ScanWindow, WorkMode
from .schedule_window import compute_scan_window, ensure_tz, is_published_within_window
from .sources.base import BaseJobSource
from .sources.registry import DEFAULT_SOURCE_REGISTRY, SourceContext, SourceRegistry
from .storage import JobStorage
from .text_utils import compute_job_fingerprint
from .tweet_formatter import extract_brazil_state, format_tweet

logger = logging.getLogger(__name__)


class JobScanner:
    """Orquestra a varredura nas fontes, filtros tech, janela temporal e persistência."""

    def __init__(
        self,
        storage: JobStorage | None = None,
        config: AppConfig | None = None,
        sources: list[BaseJobSource] | None = None,
        registry: SourceRegistry | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self.storage = storage or JobStorage(self.config.db_path)
        self.registry = registry or DEFAULT_SOURCE_REGISTRY
        self._explicit_sources: list[BaseJobSource] | None = sources

    def _source_context(self) -> SourceContext:
        return SourceContext(config=self.config, tenant_store=self.storage)

    @property
    def sources(self) -> list[BaseJobSource]:
        if self._explicit_sources is not None:
            return self._explicit_sources
        return self.registry.build_all(self._source_context())

    def _resolve_sources(self, source_names: list[str] | None) -> list[BaseJobSource]:
        if self._explicit_sources is not None:
            active = [
                s for s in self._explicit_sources if not source_names or s.name in source_names
            ]
            if not active:
                raise ValueError(f"Nenhuma fonte válida encontrada para: {source_names}")
            return active

        # Instancia sob demanda apenas as fontes selecionadas via SourceRegistry
        selected = source_names if source_names else None
        active = self.registry.build_all(self._source_context(), selected=selected)
        if not active:
            raise ValueError(f"Nenhuma fonte válida encontrada para: {source_names}")
        return active

    def list_sources_metadata(self) -> list[dict[str, str]]:
        return [s.metadata() for s in self.sources]

    def preview_window(
        self,
        *,
        mode: str = "auto",
        custom_hours: float | None = None,
        custom_start: datetime | None = None,
        source: str | None = None,
        now: datetime | None = None,
    ) -> ScanWindow:
        last_run = self.storage.get_last_completed_run(official_only=True, source=source)
        last_end = last_run.window_end if last_run else None
        return compute_scan_window(
            now=now,
            last_run_end=last_end,
            mode=mode,
            custom_hours=custom_hours,
            custom_start=custom_start,
            tz=self.config.timezone,
        )

    def _evaluate_raw_job(
        self,
        raw: RawJob,
        window: ScanWindow | None,
        *,
        bronze_job_id: int | None = None,
    ) -> tuple[Job | None, BronzeProcessingStatus]:
        if window is not None and not is_published_within_window(
            raw.published_at,
            raw.published_precision,
            window,
            tz=self.config.timezone,
        ):
            return None, BronzeProcessingStatus.OUT_OF_WINDOW

        level = classify_level(raw)
        if level is None:
            return None, BronzeProcessingStatus.WRONG_LEVEL

        if not is_tech_job(raw, extra_blacklist=self.config.extra_keywords_blacklist):
            return None, BronzeProcessingStatus.NON_TECH

        work_mode = detect_work_mode(raw)
        state_uf = "" if work_mode == WorkMode.REMOTO else extract_brazil_state(raw.location, raw.title)
        tech_tags = extract_tech_tags(raw)
        snippet = raw.description[:400].strip() if raw.description else ""
        tweet = format_tweet(
            title=raw.title,
            company=raw.company,
            location=raw.location,
            level=level,
            work_mode=work_mode,
            url=raw.url,
            tech_tags=tech_tags,
            hashtags=self.config.default_hashtags,
        )

        return (
            Job(
                source=raw.source,
                external_id=raw.external_id,
                title=raw.title,
                company=raw.company,
                location=raw.location,
                state_uf=state_uf,
                work_mode=work_mode,
                level=level,
                tech_tags=tech_tags,
                url=raw.url,
                apply_url=raw.apply_url,
                published_at=raw.published_at,
                published_precision=raw.published_precision,
                published_raw=raw.published_raw,
                description_snippet=snippet,
                tweet_text=tweet,
                status=JobStatus.NEW,
                bronze_job_id=bronze_job_id,
            ),
            BronzeProcessingStatus.ACCEPTED,
        )

    def _transform_raw_job(self, raw: RawJob, window: ScanWindow) -> Job | None:
        job, _ = self._evaluate_raw_job(raw, window)
        return job

    def run_scan(
        self,
        *,
        mode: str = "auto",
        custom_hours: float | None = None,
        custom_start: datetime | None = None,
        is_official: bool = True,
        source_names: list[str] | None = None,
        now: datetime | None = None,
        on_progress: Callable[[str], None] | None = None,
    ) -> ScanRun:
        started_at = ensure_tz(now or datetime.now(TZ), self.config.timezone)
        active_sources = self._resolve_sources(source_names)

        window_source = active_sources[0].name if len(active_sources) == 1 else None
        window = self.preview_window(
            mode=mode,
            custom_hours=custom_hours,
            custom_start=custom_start,
            source=window_source,
            now=started_at,
        )
        run = ScanRun(
            started_at=started_at,
            window_start=window.start,
            window_end=window.end,
            window_mode=window.mode,
            window_label=window.label,
            is_official=is_official,
            sources=[s.name for s in active_sources],
            status="running",
        )
        run_id = self.storage.create_scan_run(run)
        run.id = run_id

        total_fetched = 0
        total_new = 0
        total_duplicates = 0
        total_filtered_out = 0

        try:
            existing_by_source = self.storage.list_external_ids_by_source()

            def _fetch_source(src: BaseJobSource) -> list[RawJob]:
                if on_progress:
                    on_progress(f"Iniciando coleta na fonte: {src.name}...")
                return src.fetch(
                    window,
                    existing_ids=existing_by_source.get(src.name, set()),
                    on_progress=on_progress,
                )

            if len(active_sources) > 1:
                with ThreadPoolExecutor(max_workers=len(active_sources)) as executor:
                    futures = {
                        src.name: executor.submit(_fetch_source, src)
                        for src in active_sources
                    }
                    fetched_by_source = {
                        src.name: futures[src.name].result()
                        for src in active_sources
                    }
            else:
                only = active_sources[0]
                fetched_by_source = {only.name: _fetch_source(only)}

            for source in active_sources:
                raw_jobs = fetched_by_source[source.name]
                total_fetched += len(raw_jobs)

                for raw in raw_jobs:
                    with self.storage.write_lock():
                        # 1. Camada Bronze (Raw / Append-only): preserva toda vaga bruta ingerida
                        bronze_id = self.storage.insert_bronze_job(
                            raw,
                            run_id=run_id,
                            processing_status=BronzeProcessingStatus.PENDING,
                            ingested_at=started_at,
                        )

                        if self.storage.job_exists(raw.source, raw.external_id):
                            self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.DUPLICATE_ID)
                            total_duplicates += 1
                            continue

                        if self.storage.fingerprint_exists(compute_job_fingerprint(raw.company, raw.title)):
                            self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.DUPLICATE_CROSS_SOURCE)
                            total_duplicates += 1
                            continue

                        # 2. Transform (Bronze -> Silver): aplica regras de janela, senioridade e área tech
                        job, reason = self._evaluate_raw_job(raw, window, bronze_job_id=bronze_id)
                        if job is None:
                            self.storage.update_bronze_status(bronze_id, reason)
                            total_filtered_out += 1
                            continue

                        # 3. Camada Silver (jobs): grava vaga limpa e enriquecida com linhagem para Bronze
                        inserted, _ = self.storage.insert_job_if_new(job, run_id=run_id, now=started_at)
                        if inserted:
                            self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.ACCEPTED)
                            total_new += 1
                        else:
                            self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.DUPLICATE_ID)
                            total_duplicates += 1

            finished_at = ensure_tz(datetime.now(TZ), self.config.timezone)
            self.storage.complete_scan_run(
                run_id,
                status="completed",
                finished_at=finished_at,
                total_fetched=total_fetched,
                total_new=total_new,
                total_duplicates=total_duplicates,
                total_filtered_out=total_filtered_out,
            )
            run.status = "completed"
            run.finished_at = finished_at
            run.total_fetched = total_fetched
            run.total_new = total_new
            run.total_duplicates = total_duplicates
            run.total_filtered_out = total_filtered_out
            if on_progress:
                on_progress(
                    f"Concluído! {total_new} novas vagas tech salvas "
                    f"({total_duplicates} duplicadas, {total_filtered_out} filtradas)."
                )
            return run
        except Exception as exc:
            finished_at = ensure_tz(datetime.now(TZ), self.config.timezone)
            logger.exception("Falha na varredura #%s", run_id)
            self.storage.complete_scan_run(
                run_id,
                status="failed",
                finished_at=finished_at,
                total_fetched=total_fetched,
                total_new=total_new,
                total_duplicates=total_duplicates,
                total_filtered_out=total_filtered_out,
                error_message=str(exc),
            )
            run.status = "failed"
            run.finished_at = finished_at
            run.error_message = str(exc)
            raise

    def reprocess_from_bronze(
        self,
        *,
        source: str | None = None,
        limit: int = 2000,
    ) -> dict[str, int]:
        """Reprocessa offline registros da camada Bronze -> Silver sem refazer scraping HTTP.

        Útil quando regras de filtro (filters.py) ou formatação (tweet_formatter.py) evoluem:
        reavalia vagas previamente rejeitadas/pendentes na Bronze e promove novas elegíveis para a Silver.
        """
        records = self.storage.list_bronze_records(source=source, limit=limit)
        reprocessed = 0
        promoted_to_silver = 0
        still_filtered = 0
        already_in_silver = 0

        for rec in records:
            bronze_id = int(rec["id"])
            status_val = str(rec["processing_status"])
            if status_val == BronzeProcessingStatus.ACCEPTED.value:
                already_in_silver += 1
                continue

            reprocessed += 1
            raw = RawJob.from_raw_payload(rec["raw_payload"])  # type: ignore[arg-type]

            if self.storage.job_exists(raw.source, raw.external_id):
                self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.DUPLICATE_ID)
                already_in_silver += 1
                continue

            if self.storage.fingerprint_exists(compute_job_fingerprint(raw.company, raw.title)):
                self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.DUPLICATE_CROSS_SOURCE)
                already_in_silver += 1
                continue

            job, reason = self._evaluate_raw_job(raw, window=None, bronze_job_id=bronze_id)
            if job is None:
                self.storage.update_bronze_status(bronze_id, reason)
                still_filtered += 1
                continue

            run_id = rec["scan_run_id"]
            if run_id is None:
                still_filtered += 1
                continue

            inserted, _ = self.storage.insert_job_if_new(job, run_id=int(run_id))
            if inserted:
                self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.ACCEPTED)
                promoted_to_silver += 1
            else:
                self.storage.update_bronze_status(bronze_id, BronzeProcessingStatus.DUPLICATE_ID)
                already_in_silver += 1

        return {
            "bronze_scanned": len(records),
            "reprocessed": reprocessed,
            "promoted_to_silver": promoted_to_silver,
            "still_filtered": still_filtered,
            "already_in_silver": already_in_silver,
        }
