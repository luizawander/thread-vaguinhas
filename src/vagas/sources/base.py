from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

from ..models import RawJob, ScanWindow


class BaseJobSource(ABC):
    """Interface base para qualquer fonte de vagas (LinkedIn, Indeed, Gupy, etc.)."""

    name: str = "base"
    display_name: str = "Base"
    description: str = ""
    badge_text: str = "SRC"
    accent_color: str = "#1d9bf0"

    def metadata(self) -> dict[str, str]:
        return {
            "id": self.name,
            "name": self.display_name,
            "description": self.description,
            "badge": self.badge_text,
            "color": self.accent_color,
        }

    @abstractmethod
    def fetch(
        self,
        window: ScanWindow,
        *,
        existing_ids: set[str] | None = None,
        on_progress: Callable[[str], None] | None = None,
    ) -> list[RawJob]:
        """Coleta vagas brutas publicadas na janela informada."""
        raise NotImplementedError
