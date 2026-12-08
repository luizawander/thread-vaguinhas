from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class InHireTenantReader(Protocol):
    """Contrato fino somente-leitura para consulta de tenants do InHire."""

    def list_inhire_tenants(self, enabled_only: bool = False) -> list[dict[str, object]]: ...


@runtime_checkable
class InHireTenantStore(InHireTenantReader, Protocol):
    """Contrato completo para persistência de tenants do InHire."""

    def upsert_inhire_tenant(self, slug: str, display_name: str = "") -> dict[str, object]: ...

    def delete_inhire_tenant(self, slug: str) -> bool: ...
