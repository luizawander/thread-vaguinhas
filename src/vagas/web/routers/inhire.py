from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ...sources.inhire import extract_inhire_slug, validate_inhire_tenant
from ...sources.protocols import InHireTenantStore
from ..dependencies import get_tenant_store
from ..schemas import (
    InHireTenantCreateResponse,
    InHireTenantDeleteResponse,
    InHireTenantListResponse,
    InHireTenantRequest,
    InHireTenantSchema,
)

router = APIRouter(prefix="/api/inhire", tags=["inhire"])


@router.get("/tenants", response_model=InHireTenantListResponse)
def list_inhire_tenants(
    tenant_store: Annotated[InHireTenantStore, Depends(get_tenant_store)],
) -> InHireTenantListResponse:
    raw_tenants = tenant_store.list_inhire_tenants(enabled_only=False)
    tenants = [InHireTenantSchema(**t) for t in raw_tenants]
    return InHireTenantListResponse(tenants=tenants, count=len(tenants))


@router.post("/tenants", response_model=InHireTenantCreateResponse)
def add_inhire_tenant(
    payload: InHireTenantRequest,
    tenant_store: Annotated[InHireTenantStore, Depends(get_tenant_store)],
) -> InHireTenantCreateResponse:
    slug = extract_inhire_slug(payload.slug)
    if not slug:
        raise HTTPException(
            status_code=400,
            detail="Informe um slug válido (ex: contabilizei ou https://contabilizei.inhire.app/vagas).",
        )
    ok, tenant_name, jobs_count = validate_inhire_tenant(slug)
    if not ok:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Não encontrei página pública ativa no InHire para '{slug}'. "
                "Verifique o subdomínio em https://<slug>.inhire.app."
            ),
        )
    tenant = tenant_store.upsert_inhire_tenant(slug, tenant_name)
    return InHireTenantCreateResponse(
        tenant=InHireTenantSchema(**tenant),
        active_jobs_count=jobs_count,
    )


@router.delete("/tenants/{slug}", response_model=InHireTenantDeleteResponse)
def remove_inhire_tenant(
    slug: str,
    tenant_store: Annotated[InHireTenantStore, Depends(get_tenant_store)],
) -> InHireTenantDeleteResponse:
    deleted = tenant_store.delete_inhire_tenant(slug)
    if not deleted:
        raise HTTPException(status_code=404, detail="Empresa não encontrada.")
    return InHireTenantDeleteResponse(deleted=True, slug=slug)
