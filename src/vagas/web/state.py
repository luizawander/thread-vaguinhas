from __future__ import annotations

import threading
from datetime import datetime

from ..config import TZ
from .schemas import ScanStatusSchema


class ScanStateManager:
    """Gerencia o estado em memória da varredura ativa com sincronização por Lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.running: bool = False
        self.progress: str = "Ocioso"
        self.last_error: str | None = None
        self.last_run_id: int | None = None
        self.started_at: str | None = None
        self.active_sources: list[str] = []

    def snapshot(self) -> ScanStatusSchema:
        with self._lock:
            return ScanStatusSchema(
                running=self.running,
                progress=self.progress,
                last_error=self.last_error,
                last_run_id=self.last_run_id,
                started_at=self.started_at,
                active_sources=list(self.active_sources),
            )

    def start(self, progress: str, sources: list[str]) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True
            self.progress = progress
            self.last_error = None
            self.started_at = datetime.now(TZ).isoformat()
            self.active_sources = list(sources)
            return True

    def set_progress(self, message: str) -> None:
        with self._lock:
            self.progress = message

    def finish(
        self,
        *,
        run_id: int | None = None,
        error: str | None = None,
        message: str = "Concluído",
    ) -> None:
        with self._lock:
            self.running = False
            self.last_run_id = run_id
            self.last_error = error
            self.progress = message
