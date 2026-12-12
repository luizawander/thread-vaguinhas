from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from ...scanner import JobScanner
from ...storage import JobStorage
from ..dependencies import (
    ValidatedSourceFilter,
    get_scan_state,
    get_scanner,
    get_storage,
)
from ..schemas import (
    JobStatsSchema,
    ScanRunSchema,
    ScanWindowSchema,
    SourceCountsSchema,
    SourcesListResponse,
    SourceSummarySchema,
    SourceTotalsSchema,
    StatsResponse,
    WindowPreviewResponse,
)
from ..state import ScanStateManager

router = APIRouter(prefix="/api", tags=["sources"])


@router.get("/sources", response_model=SourcesListResponse)
def list_sources(
    storage: Annotated[JobStorage, Depends(get_storage)],
    scanner: Annotated[JobScanner, Depends(get_scanner)],
) -> SourcesListResponse:
    counts = storage.get_counts_by_source()
    items: list[SourceSummarySchema] = []
    total_all = 0
    new_all = 0

    for meta in scanner.list_sources_metadata():
        src_id = meta["id"]
        src_counts_raw = counts.get(
            src_id,
            {"total": 0, "new": 0, "approved": 0, "posted": 0, "ignored": 0},
        )
        src_counts = SourceCountsSchema(**src_counts_raw)
        total_all += src_counts.total
        new_all += src_counts.new
        last_run = storage.get_last_completed_run(official_only=True, source=src_id)
        items.append(
            SourceSummarySchema(
                id=src_id,
                name=meta["name"],
                description=meta["description"],
                badge=meta["badge"],
                color=meta["color"],
                counts=src_counts,
                last_official_run=ScanRunSchema.from_domain(last_run) if last_run else None,
            )
        )

    return SourcesListResponse(
        sources=items,
        totals=SourceTotalsSchema(total=total_all, new=new_all),
    )


@router.get("/window/preview", response_model=WindowPreviewResponse)
def window_preview(
    storage: Annotated[JobStorage, Depends(get_storage)],
    scanner: Annotated[JobScanner, Depends(get_scanner)],
    source: ValidatedSourceFilter,
    mode: Literal["auto", "custom"] = "auto",
    custom_hours: float | None = Query(default=None, gt=0, le=720),
) -> WindowPreviewResponse:
    src_filter = None if source == "all" else source
    win = scanner.preview_window(mode=mode, custom_hours=custom_hours, source=src_filter)
    last_run = storage.get_last_completed_run(official_only=True, source=src_filter)
    return WindowPreviewResponse(
        source=source,
        window=ScanWindowSchema.from_domain(win),
        last_official_run=ScanRunSchema.from_domain(last_run) if last_run else None,
    )


@router.get("/stats", response_model=StatsResponse)
def get_stats(
    storage: Annotated[JobStorage, Depends(get_storage)],
    scan_state: Annotated[ScanStateManager, Depends(get_scan_state)],
    source: ValidatedSourceFilter,
) -> StatsResponse:
    raw_stats = storage.get_stats(source=source)
    return StatsResponse(
        source=source,
        jobs=JobStatsSchema(**raw_stats),
        scan=scan_state.snapshot(source=source),
    )
