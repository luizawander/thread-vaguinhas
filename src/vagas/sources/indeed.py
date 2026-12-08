from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from ..config import AppConfig, IndeedSearchQuery, TZ
from ..models import PublishedPrecision, RawJob, ScanWindow
from ..schedule_window import ensure_tz
from .base import BaseJobSource

logger = logging.getLogger(__name__)


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).strip()
    if text.lower() in ("nan", "none", "nat"):
        return ""
    return text


def _parse_date_posted(val: Any, tz: ZoneInfo = TZ) -> tuple[datetime | None, PublishedPrecision, str]:
    if val is None:
        return None, PublishedPrecision.UNKNOWN, ""
    if isinstance(val, datetime):
        return ensure_tz(val, tz), PublishedPrecision.EXACT, val.strftime("%d/%m/%Y %H:%M")
    if isinstance(val, date):
        dt = datetime(val.year, val.month, val.day, tzinfo=tz)
        return dt, PublishedPrecision.DATE, val.strftime("%d/%m/%Y")

    raw = _clean_str(val)
    if not raw:
        return None, PublishedPrecision.UNKNOWN, ""

    try:
        if "T" in raw or " " in raw:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return ensure_tz(parsed, tz), PublishedPrecision.EXACT, raw
        parsed_date = datetime.strptime(raw[:10], "%Y-%m-%d").replace(tzinfo=tz)
        return parsed_date, PublishedPrecision.DATE, parsed_date.strftime("%d/%m/%Y")
    except ValueError:
        return None, PublishedPrecision.UNKNOWN, raw


def record_to_raw_job(
    record: dict[str, Any],
    *,
    hint_level: str | None = None,
    tz: ZoneInfo = TZ,
) -> RawJob | None:
    """Converte um registro do Indeed (dict / linha do DataFrame JobSpy) em RawJob."""
    title = _clean_str(record.get("title"))
    url = _clean_str(record.get("job_url"))
    if not title or not url:
        return None

    external_id = _clean_str(record.get("id"))
    if not external_id:
        # Fallback: extrai jk= da URL do Indeed ou usa a própria URL
        if "jk=" in url:
            external_id = url.split("jk=")[1].split("&")[0]
        else:
            external_id = url.rstrip("/").split("/")[-1]

    company = _clean_str(record.get("company")) or "Empresa não informada"
    location = _clean_str(record.get("location")) or "Brasil"
    description = _clean_str(record.get("description"))
    apply_url = _clean_str(record.get("job_url_direct")) or None
    if apply_url == url:
        apply_url = None

    is_remote = record.get("is_remote")
    wfh_type = _clean_str(record.get("work_from_home_type"))
    if is_remote is True:
        work_mode_hint = f"remoto {wfh_type}".strip()
    else:
        work_mode_hint = wfh_type

    job_type = _clean_str(record.get("job_type")).lower()
    seniority_raw = "Internship" if "intern" in job_type else ""

    published_at, precision, published_raw = _parse_date_posted(record.get("date_posted"), tz=tz)

    return RawJob(
        source="indeed",
        external_id=external_id,
        title=title,
        company=company,
        location=location,
        url=url,
        published_at=published_at,
        published_precision=precision,
        published_raw=published_raw,
        work_mode_hint=work_mode_hint,
        description=description,
        apply_url=apply_url,
        hint_level=hint_level,
        seniority_raw=seniority_raw,
    )


class IndeedJobSource(BaseJobSource):
    name = "indeed"
    display_name = "Indeed"
    description = "Indeed Brasil · Estágio, Trainee e Júnior (via busca pública)"
    badge_text = "id"
    accent_color = "#2557a7"

    def __init__(
        self,
        config: AppConfig | None = None,
        scraper_fn: Callable[..., Any] | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self._scraper_fn = scraper_fn

    def _get_scraper(self) -> Callable[..., Any]:
        if self._scraper_fn is not None:
            return self._scraper_fn
        try:
            from jobspy import scrape_jobs
        except ImportError as exc:
            raise RuntimeError(
                "Dependência 'python-jobspy' não instalada. Execute: pip install python-jobspy"
            ) from exc
        return scrape_jobs

    def _hours_old_for_window(self, window: ScanWindow) -> int:
        total_sec = window.duration_seconds + self.config.window_safety_margin_sec
        return max(1, math.ceil(total_sec / 3600))

    def _fetch_query(
        self,
        scrape_fn: Callable[..., Any],
        query: IndeedSearchQuery,
        hours_old: int,
        results_wanted: int,
    ) -> list[RawJob]:
        try:
            df = scrape_fn(
                site_name=["indeed"],
                search_term=query.keywords,
                location=self.config.indeed_location,
                results_wanted=results_wanted,
                hours_old=hours_old,
                country_indeed=self.config.indeed_country,
                verbose=0,
            )
        except Exception as exc:
            logger.warning("Erro ao consultar Indeed para '%s': %s", query.keywords, exc)
            return []

        if df is None or len(df) == 0:
            return []

        records = df.to_dict(orient="records") if hasattr(df, "to_dict") else list(df)
        jobs: list[RawJob] = []
        for rec in records:
            raw = record_to_raw_job(rec, hint_level=query.hint_level, tz=self.config.timezone)
            if raw is not None:
                jobs.append(raw)
        return jobs

    def fetch(
        self,
        window: ScanWindow,
        *,
        existing_ids: set[str] | None = None,
        on_progress: Callable[[str], None] | None = None,
    ) -> list[RawJob]:
        scrape_fn = self._get_scraper()
        hours_old = self._hours_old_for_window(window)
        # Cada "página" selecionada pelo usuário equivale a `indeed_results_per_page` vagas por query
        results_wanted = max(10, self.config.indeed_results_per_page * self.config.indeed_pages_per_query)

        unique_jobs: dict[str, RawJob] = {}
        queries = self.config.indeed_queries
        total_queries = len(queries)

        for idx, query in enumerate(queries, start=1):
            if on_progress:
                on_progress(
                    f"Indeed [{idx}/{total_queries}]: buscando '{query.keywords}' (últimas {hours_old}h)..."
                )
            batch = self._fetch_query(scrape_fn, query, hours_old, results_wanted)
            for job in batch:
                if job.external_id not in unique_jobs:
                    unique_jobs[job.external_id] = job
            time.sleep(self.config.indeed_request_delay_sec)

        return list(unique_jobs.values())
