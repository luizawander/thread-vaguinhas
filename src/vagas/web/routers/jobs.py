from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from ...config import AppConfig
from ...services.export_service import export_jobs_to_csv
from ...storage import JobStorage
from ...tweet_formatter import format_tweet, pack_thread_tweets, twitter_char_length
from ..dependencies import ValidatedSourceFilter, get_config, get_storage
from ..schemas import (
    ClearApprovedResponse,
    ClearJobsResponse,
    JobListResponse,
    JobPatchRequest,
    JobSchema,
    JobSingleResponse,
    ThreadPreviewResponse,
    ThreadTweetSchema,
)

router = APIRouter(prefix="/api", tags=["jobs"])


@router.get("/jobs", response_model=JobListResponse)
def list_jobs(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
    level: str = "all",
    work_mode: str = "all",
    status: str = "all",
    run_id: int | None = None,
    search: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
) -> JobListResponse:
    jobs = storage.list_jobs(
        level=level,
        work_mode=work_mode,
        status=status,
        source=source,
        run_id=run_id,
        search=search,
        limit=limit,
    )
    items = [JobSchema.from_domain(job) for job in jobs]
    return JobListResponse(jobs=items, count=len(items))


@router.get("/jobs/export.csv")
def export_jobs_csv(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
    level: str = "all",
    work_mode: str = "all",
    status: str = "all",
    run_id: int | None = None,
    search: str | None = None,
) -> StreamingResponse:
    jobs = storage.list_jobs(
        level=level,
        work_mode=work_mode,
        status=status,
        source=source,
        run_id=run_id,
        search=search,
        limit=1000,
    )
    csv_content, filename = export_jobs_to_csv(jobs, source=source)
    return StreamingResponse(
        iter([csv_content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/jobs", response_model=ClearJobsResponse)
def clear_jobs(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
) -> ClearJobsResponse:
    deleted = storage.clear_jobs(source=source)
    return ClearJobsResponse(deleted_count=deleted, source=source)


@router.post("/jobs/clear-approved", response_model=ClearApprovedResponse)
def clear_approved_jobs(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
) -> ClearApprovedResponse:
    cleared = storage.clear_approved_jobs(source=source)
    return ClearApprovedResponse(cleared_count=cleared, source=source)


@router.patch("/jobs/{job_id}", response_model=JobSingleResponse)
def patch_job(
    job_id: int,
    payload: JobPatchRequest,
    storage: Annotated[JobStorage, Depends(get_storage)],
) -> JobSingleResponse:
    updated = storage.update_job(
        job_id,
        status=payload.status,
        tweet_text=payload.tweet_text,
        level=payload.level,
        work_mode=payload.work_mode,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Vaga não encontrada.")
    return JobSingleResponse(job=JobSchema.from_domain(updated))


@router.post("/jobs/{job_id}/regenerate-tweet", response_model=JobSingleResponse)
def regenerate_tweet(
    job_id: int,
    storage: Annotated[JobStorage, Depends(get_storage)],
    cfg: Annotated[AppConfig, Depends(get_config)],
) -> JobSingleResponse:
    job = storage.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Vaga não encontrada.")
    new_text = format_tweet(
        title=job.title,
        company=job.company,
        location=job.location,
        level=job.level,
        work_mode=job.work_mode,
        url=job.url,
        tech_tags=job.tech_tags,
        hashtags=cfg.default_hashtags,
    )
    updated = storage.update_job(job_id, tweet_text=new_text)
    assert updated is not None
    return JobSingleResponse(job=JobSchema.from_domain(updated))


@router.get("/thread/preview", response_model=ThreadPreviewResponse)
def build_thread_preview(
    storage: Annotated[JobStorage, Depends(get_storage)],
    source: ValidatedSourceFilter,
    status: str = "approved",
    level: str = "all",
    work_mode: str = "all",
    run_id: int | None = None,
    search: str | None = None,
) -> ThreadPreviewResponse:
    jobs = storage.list_jobs(
        level=level,
        work_mode=work_mode,
        status=status,
        source=source,
        run_id=run_id,
        search=search,
        limit=300,
    )
    blocks = [j.tweet_text for j in jobs]
    packed = pack_thread_tweets(blocks)
    return ThreadPreviewResponse(
        total_jobs=len(jobs),
        total_tweets=len(packed),
        tweets=[
            ThreadTweetSchema(
                index=idx,
                text=txt,
                char_count=twitter_char_length(txt),
            )
            for idx, txt in enumerate(packed, start=1)
        ],
    )
