from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ...services.scan_runner import (
    BackgroundScanService,
    ScanAlreadyRunningError,
    ScanTriggerParams,
    UnknownSourcesError,
)
from ...storage import JobStorage
from ..dependencies import (
    ValidatedSourceFilter,
    get_scan_service,
    get_scan_state,
    get_storage,
)
from ..schemas import (
    ScanRequest,
    ScanRunListResponse,
    ScanRunSchema,
    ScanStatusSchema,
    TriggerScanResponse,
)
from ..state import ScanStateManager

router = APIRouter(prefix="/api", tags=["scan"])


@router.get("/runs", response_model=ScanRunListResponse)
def list_runs(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
    limit: int = Query(default=20, ge=1, le=100),
) -> ScanRunListResponse:
    runs = storage.list_scan_runs(limit=limit, source=source)
    return ScanRunListResponse(runs=[ScanRunSchema.from_domain(r) for r in runs])


@router.get("/scan/status", response_model=ScanStatusSchema)
def get_scan_status(
    scan_state: Annotated[ScanStateManager, Depends(get_scan_state)],
    source: ValidatedSourceFilter,
) -> ScanStatusSchema:
    return scan_state.snapshot(source=source)


@router.post("/scan", response_model=TriggerScanResponse)
def trigger_scan(
    payload: ScanRequest,
    scan_service: Annotated[BackgroundScanService, Depends(get_scan_service)],
) -> TriggerScanResponse:
    params = ScanTriggerParams(
        mode=payload.mode,
        custom_hours=payload.custom_hours,
        is_official=payload.is_official,
        sources=payload.sources,
        pages_per_query=payload.pages_per_query,
        fetch_details=payload.fetch_details,
    )
    try:
        snapshot = scan_service.trigger(params)
    except UnknownSourcesError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ScanAlreadyRunningError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return TriggerScanResponse(started=True, scan=snapshot)
