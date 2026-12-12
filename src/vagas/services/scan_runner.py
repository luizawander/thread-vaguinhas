from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass

from ..config import AppConfig
from ..scanner import JobScanner
from ..sources.registry import SourceRegistry
from ..storage import JobStorage
from ..web.schemas import ScanStatusSchema
from ..web.state import ScanStateManager


class ScanAlreadyRunningError(RuntimeError):
    """Disparado quando uma nova varredura é solicitada enquanto outra está em andamento."""


class UnknownSourcesError(ValueError):
    """Disparado quando uma ou mais fontes solicitadas não existem no SourceRegistry."""

    def __init__(self, unknown: list[str], available: tuple[str, ...]) -> None:
        self.unknown = unknown
        self.available = available
        super().__init__(
            f"Fontes desconhecidas: {', '.join(unknown)}. Disponíveis: {', '.join(available)}."
        )


@dataclass(frozen=True)
class ScanTriggerParams:
    mode: str = "auto"
    custom_hours: float | None = None
    is_official: bool = True
    sources: list[str] | None = None
    pages_per_query: int | None = None
    fetch_details: bool = True


class BackgroundScanService:
    """Orquestra o disparo assíncrono de varreduras desacoplado da camada HTTP."""

    def __init__(
        self,
        *,
        config: AppConfig,
        storage: JobStorage,
        scan_state: ScanStateManager,
        registry: SourceRegistry,
        thread_starter: Callable[[Callable[[], None]], None] | None = None,
    ) -> None:
        self._config = config
        self._storage = storage
        self._scan_state = scan_state
        self._registry = registry
        self._thread_starter = thread_starter or self._default_thread_starter

    @staticmethod
    def _default_thread_starter(target: Callable[[], None]) -> None:
        threading.Thread(target=target, daemon=True).start()

    def trigger(self, params: ScanTriggerParams) -> ScanStatusSchema:
        raw_sources = [s for s in (params.sources or []) if s]
        is_all_request = not raw_sources or "all" in raw_sources
        requested_sources = [s for s in raw_sources if s != "all"]
        unknown = [s for s in requested_sources if not self._registry.is_registered(s)]
        if unknown:
            raise UnknownSourcesError(unknown=unknown, available=self._registry.names())

        if is_all_request:
            target_sources = list(self._registry.names())
            started_sources = self._scan_state.start_available("Preparando varredura...", target_sources)
            if not started_sources:
                raise ScanAlreadyRunningError("Todas as fontes já estão com varredura em andamento.")
        else:
            # Remove duplicatas preservando ordem
            unique_sources = list(dict.fromkeys(requested_sources))
            if not self._scan_state.start("Preparando varredura...", unique_sources):
                running_now = set(self._scan_state.running_sources())
                conflicts = [s for s in unique_sources if s in running_now]
                conflict_label = ", ".join(conflicts) if conflicts else ", ".join(unique_sources)
                raise ScanAlreadyRunningError(
                    f"Já existe uma varredura em andamento para: {conflict_label}."
                )
            started_sources = unique_sources

        run_cfg = self._config.with_scan_overrides(
            pages_per_query=params.pages_per_query,
            fetch_details=params.fetch_details,
        )

        def make_worker(source_name: str) -> Callable[[], None]:
            def worker() -> None:
                scanner = JobScanner(
                    storage=self._storage,
                    config=run_cfg,
                    registry=self._registry,
                )
                try:
                    run = scanner.run_scan(
                        mode=params.mode,
                        custom_hours=params.custom_hours,
                        is_official=params.is_official,
                        source_names=[source_name],
                        on_progress=lambda msg: self._scan_state.set_progress(
                            msg, source=source_name
                        ),
                    )
                    src_label = ", ".join(run.sources)
                    self._scan_state.finish(
                        run_id=run.id,
                        sources=[source_name],
                        message=(
                            f"Varredura #{run.id} ({src_label}) concluída: {run.total_new} novas vagas "
                            f"({run.total_duplicates} duplicadas, {run.total_filtered_out} filtradas)."
                        ),
                    )
                except Exception as exc:
                    self._scan_state.finish(
                        error=str(exc),
                        sources=[source_name],
                        message=f"Erro na varredura ({source_name}): {exc}",
                    )

            return worker

        for src_name in started_sources:
            self._thread_starter(make_worker(src_name))

        snapshot_source = started_sources[0] if len(started_sources) == 1 else None
        return self._scan_state.snapshot(source=snapshot_source)
