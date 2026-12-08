from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ..config import AppConfig
from ..scanner import JobScanner
from ..services.scan_runner import BackgroundScanService
from ..sources.protocols import InHireTenantStore
from ..sources.registry import SourceRegistry
from ..storage import JobStorage
from .state import ScanStateManager


@dataclass(frozen=True)
class AppContainer:
    """Container de dependências da aplicação web anexado a `app.state.container`."""

    config: AppConfig
    storage: JobStorage
    scan_state: ScanStateManager
    registry: SourceRegistry


def get_container(request: Request) -> AppContainer:
    return request.app.state.container


def get_config(container: Annotated[AppContainer, Depends(get_container)]) -> AppConfig:
    return container.config


def get_storage(container: Annotated[AppContainer, Depends(get_container)]) -> JobStorage:
    return container.storage


def get_tenant_store(
    container: Annotated[AppContainer, Depends(get_container)],
) -> InHireTenantStore:
    return container.storage


def get_scan_state(
    container: Annotated[AppContainer, Depends(get_container)],
) -> ScanStateManager:
    return container.scan_state


def get_registry(
    container: Annotated[AppContainer, Depends(get_container)],
) -> SourceRegistry:
    return container.registry


def get_scanner(
    container: Annotated[AppContainer, Depends(get_container)],
) -> JobScanner:
    return JobScanner(
        storage=container.storage,
        config=container.config,
        registry=container.registry,
    )


def get_scan_service(
    container: Annotated[AppContainer, Depends(get_container)],
) -> BackgroundScanService:
    return BackgroundScanService(
        config=container.config,
        storage=container.storage,
        scan_state=container.scan_state,
        registry=container.registry,
    )


def validate_source_filter(
    registry: Annotated[SourceRegistry, Depends(get_registry)],
    source: str | None = "all",
) -> str:
    """Valida o parâmetro de query `source` contra o SourceRegistry (aceita 'all' ou fonte registrada)."""
    clean = (source or "").strip().lower()
    if not clean or clean == "all":
        return "all"
    if not registry.is_registered(clean):
        valid = ", ".join(registry.cli_choices(include_all=True))
        raise HTTPException(
            status_code=400,
            detail=f"Fonte desconhecida: '{source}'. Disponíveis: {valid}.",
        )
    return clean


ValidatedSourceFilter = Annotated[str, Depends(validate_source_filter)]
