from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ...scanner import JobScanner
from ...storage import JobStorage
from ..dependencies import ValidatedSourceFilter, get_scanner, get_storage
from ..schemas import MedallionSummaryResponse, ReprocessBronzeResponse

router = APIRouter(prefix="/api/medallion", tags=["medallion"])


@router.get("/summary", response_model=MedallionSummaryResponse)
def get_medallion_summary(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
) -> MedallionSummaryResponse:
    """Retorna o panorama das camadas Bronze, Silver e Gold (funil de qualidade + métricas de mercado)."""
    summary = storage.get_medallion_summary(source=source)
    return MedallionSummaryResponse.model_validate(summary)


@router.post("/reprocess", response_model=ReprocessBronzeResponse)
def reprocess_bronze_layer(
    scanner: Annotated[JobScanner, Depends(get_scanner)],
    source: ValidatedSourceFilter,
) -> ReprocessBronzeResponse:
    """Reprocessa offline registros da camada Bronze -> Silver sem novas requisições externas."""
    src_filter = None if source == "all" else source
    result = scanner.reprocess_from_bronze(source=src_filter)
    return ReprocessBronzeResponse(source=source, **result)
