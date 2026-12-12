from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..models import Job, JobLevel, JobStatus, PublishedPrecision, ScanRun, ScanWindow, WorkMode
from ..tweet_formatter import twitter_char_length


# ---------- Requests ----------


class ScanRequest(BaseModel):
    mode: Literal["auto", "custom"] = "auto"
    custom_hours: float | None = Field(default=None, gt=0, le=720)
    is_official: bool = True
    sources: list[str] | None = None
    pages_per_query: int | None = Field(default=None, ge=1, le=5)
    fetch_details: bool = True


class JobPatchRequest(BaseModel):
    status: JobStatus | None = None
    tweet_text: str | None = None
    level: JobLevel | None = None
    work_mode: WorkMode | None = None


class InHireTenantRequest(BaseModel):
    slug: str = Field(..., min_length=1, max_length=200)


# ---------- Shared Domain Schemas ----------


class HealthResponse(BaseModel):
    status: str


class ScanWindowSchema(BaseModel):
    start: str
    end: str
    mode: str
    label: str
    duration_seconds: int
    duration_hours: float

    @classmethod
    def from_domain(cls, window: ScanWindow) -> ScanWindowSchema:
        return cls(
            start=window.start.isoformat(),
            end=window.end.isoformat(),
            mode=window.mode,
            label=window.label,
            duration_seconds=window.duration_seconds,
            duration_hours=round(window.duration_seconds / 3600, 2),
        )


class ScanRunSchema(BaseModel):
    id: int | None = None
    started_at: str
    finished_at: str | None = None
    window_start: str
    window_end: str
    window_mode: str
    window_label: str
    is_official: bool
    sources: list[str]
    status: str
    total_fetched: int
    total_new: int
    total_duplicates: int
    total_filtered_out: int
    error_message: str | None = None

    @classmethod
    def from_domain(cls, run: ScanRun) -> ScanRunSchema:
        return cls(
            id=run.id,
            started_at=run.started_at.isoformat(),
            finished_at=run.finished_at.isoformat() if run.finished_at else None,
            window_start=run.window_start.isoformat(),
            window_end=run.window_end.isoformat(),
            window_mode=run.window_mode,
            window_label=run.window_label,
            is_official=run.is_official,
            sources=list(run.sources),
            status=run.status,
            total_fetched=run.total_fetched,
            total_new=run.total_new,
            total_duplicates=run.total_duplicates,
            total_filtered_out=run.total_filtered_out,
            error_message=run.error_message,
        )


class SourceScanStatusSchema(BaseModel):
    source: str
    running: bool
    progress: str
    last_error: str | None = None
    last_run_id: int | None = None
    started_at: str | None = None


class ScanStatusSchema(BaseModel):
    running: bool
    progress: str
    last_error: str | None = None
    last_run_id: int | None = None
    started_at: str | None = None
    active_sources: list[str] = Field(default_factory=list)
    by_source: dict[str, SourceScanStatusSchema] = Field(default_factory=dict)


class SourceCountsSchema(BaseModel):
    total: int = 0
    new: int = 0
    approved: int = 0
    posted: int = 0
    ignored: int = 0


class SourceSummarySchema(BaseModel):
    id: str
    name: str
    description: str
    badge: str
    color: str
    counts: SourceCountsSchema
    last_official_run: ScanRunSchema | None = None


class SourceTotalsSchema(BaseModel):
    total: int
    new: int


class SourcesListResponse(BaseModel):
    sources: list[SourceSummarySchema]
    totals: SourceTotalsSchema


class WindowPreviewResponse(BaseModel):
    source: str
    window: ScanWindowSchema
    last_official_run: ScanRunSchema | None = None


class JobStatsSchema(BaseModel):
    total: int
    by_status: dict[str, int]
    by_level: dict[str, int]
    by_work_mode: dict[str, int]


class StatsResponse(BaseModel):
    source: str
    jobs: JobStatsSchema
    scan: ScanStatusSchema


class ScanRunListResponse(BaseModel):
    runs: list[ScanRunSchema]


class TriggerScanResponse(BaseModel):
    started: bool
    scan: ScanStatusSchema


# ---------- InHire Tenants ----------


class InHireTenantSchema(BaseModel):
    slug: str
    display_name: str
    enabled: bool
    created_at: str


class InHireTenantListResponse(BaseModel):
    tenants: list[InHireTenantSchema]
    count: int


class InHireTenantCreateResponse(BaseModel):
    tenant: InHireTenantSchema
    active_jobs_count: int


class InHireTenantDeleteResponse(BaseModel):
    deleted: bool
    slug: str


# ---------- Jobs & Threads ----------


class JobSchema(BaseModel):
    id: int | None = None
    source: str
    external_id: str
    title: str
    company: str
    location: str
    work_mode: WorkMode
    level: JobLevel
    tech_tags: list[str]
    url: str
    apply_url: str | None = None
    published_at: str | None = None
    published_precision: PublishedPrecision
    published_raw: str
    description_snippet: str
    tweet_text: str
    tweet_char_count: int
    status: JobStatus
    first_seen_run_id: int | None = None
    first_seen_at: str | None = None
    updated_at: str | None = None

    @classmethod
    def from_domain(cls, job: Job) -> JobSchema:
        return cls(
            id=job.id,
            source=job.source,
            external_id=job.external_id,
            title=job.title,
            company=job.company,
            location=job.location,
            work_mode=job.work_mode,
            level=job.level,
            tech_tags=list(job.tech_tags),
            url=job.url,
            apply_url=job.apply_url,
            published_at=job.published_at.isoformat() if job.published_at else None,
            published_precision=job.published_precision,
            published_raw=job.published_raw,
            description_snippet=job.description_snippet,
            tweet_text=job.tweet_text,
            tweet_char_count=twitter_char_length(job.tweet_text),
            status=job.status,
            first_seen_run_id=job.first_seen_run_id,
            first_seen_at=job.first_seen_at.isoformat() if job.first_seen_at else None,
            updated_at=job.updated_at.isoformat() if job.updated_at else None,
        )


class JobListResponse(BaseModel):
    jobs: list[JobSchema]
    count: int


class JobSingleResponse(BaseModel):
    job: JobSchema


class ClearApprovedResponse(BaseModel):
    cleared_count: int
    source: str


class ClearJobsResponse(BaseModel):
    deleted_count: int
    source: str


class ThreadTweetSchema(BaseModel):
    index: int
    text: str
    char_count: int


class ThreadPreviewResponse(BaseModel):
    total_jobs: int
    total_tweets: int
    tweets: list[ThreadTweetSchema]


# ---------- Medallion Architecture Schemas ----------


class BronzeLayerSummarySchema(BaseModel):
    total: int
    by_processing_status: dict[str, int]


class SilverLayerSummarySchema(BaseModel):
    total: int
    with_bronze_lineage: int


class QualityFunnelRowSchema(BaseModel):
    source: str
    bronze_total: int
    accepted: int
    duplicate_id: int
    duplicate_cross_source: int
    out_of_window: int
    wrong_level: int
    non_tech: int
    yield_rate_pct: float


class MarketMetricRowSchema(BaseModel):
    source: str
    level: str
    work_mode: str
    region_key: str
    total_jobs: int
    curated_jobs: int


class GoldLayerSummarySchema(BaseModel):
    thread_ready_jobs: int
    quality_funnel: list[QualityFunnelRowSchema]
    market_metrics: list[MarketMetricRowSchema]


class MedallionSummaryResponse(BaseModel):
    source: str
    bronze: BronzeLayerSummarySchema
    silver: SilverLayerSummarySchema
    gold: GoldLayerSummarySchema


class ReprocessBronzeResponse(BaseModel):
    source: str
    bronze_scanned: int
    reprocessed: int
    promoted_to_silver: int
    still_filtered: int
    already_in_silver: int
