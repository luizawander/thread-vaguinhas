from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..config import AppConfig
from .base import BaseJobSource
from .indeed import IndeedJobSource
from .inhire import InHireJobSource
from .linkedin import LinkedInJobSource
from .protocols import InHireTenantStore


@dataclass(frozen=True)
class SourceContext:
    """Dependências compartilhadas fornecidas às factories de fontes na composição."""

    config: AppConfig
    tenant_store: InHireTenantStore | None = None
    services: Mapping[str, Any] = field(default_factory=dict)

    def get_service(self, key: str, default: Any = None) -> Any:
        return self.services.get(key, default)


SourceFactory = Callable[[SourceContext], BaseJobSource]


class SourceRegistry:
    """Registro central de fontes de vagas, evitando acoplamento hardcoded em CLI/Web/Scanner."""

    def __init__(self) -> None:
        self._factories: dict[str, SourceFactory] = {}

    def register(self, name: str, factory: SourceFactory) -> None:
        clean = name.strip().lower()
        if not clean:
            raise ValueError("Nome da fonte não pode ser vazio.")
        self._factories[clean] = factory

    def names(self) -> tuple[str, ...]:
        return tuple(self._factories.keys())

    def cli_choices(self, *, include_all: bool = True) -> tuple[str, ...]:
        return (("all",) if include_all else ()) + self.names()

    def is_registered(self, name: str) -> bool:
        return name.strip().lower() in self._factories

    def build(self, name: str, context: SourceContext) -> BaseJobSource:
        clean = name.strip().lower()
        if clean not in self._factories:
            valid = ", ".join(self.names())
            raise ValueError(f"Fonte desconhecida: '{name}'. Fontes registradas: {valid}")
        return self._factories[clean](context)

    def build_all(
        self,
        context: SourceContext,
        selected: list[str] | None = None,
    ) -> list[BaseJobSource]:
        target_names = selected if selected else list(self._factories.keys())
        return [self.build(name, context) for name in target_names]


def _build_inhire_source(ctx: SourceContext) -> BaseJobSource:
    on_resolved = (
        ctx.tenant_store.upsert_inhire_tenant
        if ctx.tenant_store is not None
        else None
    )
    return InHireJobSource(
        config=ctx.config,
        tenant_reader=ctx.tenant_store,
        on_tenant_resolved=on_resolved,
    )


def build_default_registry() -> SourceRegistry:
    registry = SourceRegistry()
    registry.register("linkedin", lambda ctx: LinkedInJobSource(ctx.config))
    registry.register("indeed", lambda ctx: IndeedJobSource(ctx.config))
    registry.register("inhire", _build_inhire_source)
    return registry


DEFAULT_SOURCE_REGISTRY = build_default_registry()
