from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from ..config import AppConfig
from ..sources.registry import DEFAULT_SOURCE_REGISTRY, SourceRegistry
from ..storage import JobStorage
from .dependencies import AppContainer
from .routers import ALL_ROUTERS
from .schemas import InHireTenantRequest, JobPatchRequest, ScanRequest
from .state import ScanStateManager

STATIC_DIR = Path(__file__).resolve().parent / "static"

__all__ = [
    "InHireTenantRequest",
    "JobPatchRequest",
    "ScanRequest",
    "ScanStateManager",
    "create_app",
]


def create_app(
    config: AppConfig | None = None,
    *,
    registry: SourceRegistry | None = None,
) -> FastAPI:
    cfg = config or AppConfig()
    container = AppContainer(
        config=cfg,
        storage=JobStorage(cfg.db_path),
        scan_state=ScanStateManager(),
        registry=registry or DEFAULT_SOURCE_REGISTRY,
    )

    app = FastAPI(title="Thread de Vaguinhas", version="0.2.0")
    app.state.container = container
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    for router in ALL_ROUTERS:
        app.include_router(router)

    return app
