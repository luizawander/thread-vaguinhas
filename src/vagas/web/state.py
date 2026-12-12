from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime

from ..config import TZ
from .schemas import ScanStatusSchema, SourceScanStatusSchema


@dataclass
class _SourceScanState:
    running: bool = False
    progress: str = "Ocioso"
    last_error: str | None = None
    last_run_id: int | None = None
    started_at: str | None = None
    updated_seq: int = 0


class ScanStateManager:
    """Gerencia o estado em memória das varreduras por fonte com sincronização por Lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: dict[str, _SourceScanState] = {}
        self._seq: int = 0

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _get_or_create(self, source: str) -> _SourceScanState:
        state = self._states.get(source)
        if state is None:
            state = _SourceScanState()
            self._states[source] = state
        return state

    def running_sources(self) -> list[str]:
        with self._lock:
            return [src for src, st in self._states.items() if st.running]

    def snapshot(self, source: str | None = None) -> ScanStatusSchema:
        with self._lock:
            by_source = {
                src: SourceScanStatusSchema(
                    source=src,
                    running=st.running,
                    progress=st.progress,
                    last_error=st.last_error,
                    last_run_id=st.last_run_id,
                    started_at=st.started_at,
                )
                for src, st in self._states.items()
            }
            active_sources = [src for src, st in self._states.items() if st.running]

            if source and source != "all":
                st = self._states.get(source)
                return ScanStatusSchema(
                    running=st.running if st else False,
                    progress=st.progress if st else "Ocioso",
                    last_error=st.last_error if st else None,
                    last_run_id=st.last_run_id if st else None,
                    started_at=st.started_at if st else None,
                    active_sources=active_sources,
                    by_source=by_source,
                )

            if active_sources:
                if len(active_sources) == 1:
                    st = self._states[active_sources[0]]
                    return ScanStatusSchema(
                        running=True,
                        progress=st.progress,
                        last_error=st.last_error,
                        last_run_id=st.last_run_id,
                        started_at=st.started_at,
                        active_sources=active_sources,
                        by_source=by_source,
                    )

                parts = [f"{src}: {self._states[src].progress}" for src in active_sources]
                latest = max((self._states[s] for s in active_sources), key=lambda x: x.updated_seq)
                earliest_start = min(
                    (self._states[s].started_at for s in active_sources if self._states[s].started_at),
                    default=None,
                )
                return ScanStatusSchema(
                    running=True,
                    progress=f"Em paralelo ({len(active_sources)} fontes) · " + " | ".join(parts),
                    last_error=latest.last_error,
                    last_run_id=latest.last_run_id,
                    started_at=earliest_start,
                    active_sources=active_sources,
                    by_source=by_source,
                )

            if self._states:
                latest = max(self._states.values(), key=lambda x: x.updated_seq)
                return ScanStatusSchema(
                    running=False,
                    progress=latest.progress,
                    last_error=latest.last_error,
                    last_run_id=latest.last_run_id,
                    started_at=latest.started_at,
                    active_sources=[],
                    by_source=by_source,
                )

            return ScanStatusSchema(
                running=False,
                progress="Ocioso",
                last_error=None,
                last_run_id=None,
                started_at=None,
                active_sources=[],
                by_source={},
            )

    def start(self, progress: str, sources: list[str]) -> bool:
        """Inicia atomicamente todas as fontes informadas; falha se alguma delas já estiver rodando."""
        targets = [s for s in sources if s] or ["all"]
        with self._lock:
            if targets == ["all"]:
                if any(st.running for st in self._states.values()):
                    return False
            elif any(self._states.get(s) and self._states[s].running for s in targets):
                return False

            now_iso = datetime.now(TZ).isoformat()
            seq = self._next_seq()
            for src in targets:
                st = self._get_or_create(src)
                st.running = True
                st.progress = progress
                st.last_error = None
                st.started_at = now_iso
                st.updated_seq = seq
            return True

    def start_available(self, progress: str, sources: list[str]) -> list[str]:
        """Inicia atomicamente apenas as fontes ainda ociosas e retorna quais foram iniciadas."""
        targets = [s for s in sources if s]
        with self._lock:
            idle = [s for s in targets if not (self._states.get(s) and self._states[s].running)]
            if not idle:
                return []

            now_iso = datetime.now(TZ).isoformat()
            seq = self._next_seq()
            for src in idle:
                st = self._get_or_create(src)
                st.running = True
                st.progress = progress
                st.last_error = None
                st.started_at = now_iso
                st.updated_seq = seq
            return idle

    def set_progress(self, message: str, source: str | None = None) -> None:
        with self._lock:
            seq = self._next_seq()
            if source:
                st = self._get_or_create(source)
                st.progress = message
                st.updated_seq = seq
                return

            for st in self._states.values():
                if st.running:
                    st.progress = message
                    st.updated_seq = seq

    def finish(
        self,
        *,
        run_id: int | None = None,
        error: str | None = None,
        message: str = "Concluído",
        sources: list[str] | None = None,
    ) -> None:
        with self._lock:
            targets = (
                [s for s in sources if s]
                if sources is not None
                else [src for src, st in self._states.items() if st.running]
            )
            seq = self._next_seq()
            for src in targets:
                st = self._get_or_create(src)
                st.running = False
                st.last_run_id = run_id
                st.last_error = error
                st.progress = message
                st.updated_seq = seq
