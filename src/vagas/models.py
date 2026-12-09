from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class JobLevel(StrEnum):
    ESTAGIO = "estagio"
    TRAINEE = "trainee"
    JUNIOR = "junior"


class WorkMode(StrEnum):
    REMOTO = "remoto"
    HIBRIDO = "hibrido"
    PRESENCIAL = "presencial"
    NAO_INFORMADO = "nao_informado"


class JobStatus(StrEnum):
    NEW = "new"
    APPROVED = "approved"
    POSTED = "posted"
    IGNORED = "ignored"


class PublishedPrecision(StrEnum):
    EXACT = "exact"
    RELATIVE = "relative"
    DATE = "date"
    UNKNOWN = "unknown"


class BronzeProcessingStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DUPLICATE_ID = "duplicate_id"
    DUPLICATE_CROSS_SOURCE = "duplicate_cross_source"
    OUT_OF_WINDOW = "out_of_window"
    WRONG_LEVEL = "wrong_level"
    NON_TECH = "non_tech"


@dataclass(frozen=True)
class ScanWindow:
    start: datetime
    end: datetime
    mode: str  # "auto" | "custom"
    label: str

    @property
    def duration_seconds(self) -> int:
        return max(60, int((self.end - self.start).total_seconds()))

    def to_dict(self) -> dict[str, object]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "mode": self.mode,
            "label": self.label,
            "duration_seconds": self.duration_seconds,
            "duration_hours": round(self.duration_seconds / 3600, 2),
        }


@dataclass
class RawJob:
    source: str
    external_id: str
    title: str
    company: str
    location: str
    url: str
    published_at: datetime | None = None
    published_precision: PublishedPrecision = PublishedPrecision.UNKNOWN
    published_raw: str = ""
    work_mode_hint: str = ""
    description: str = ""
    apply_url: str | None = None
    hint_level: str | None = None
    seniority_raw: str = ""

    def to_raw_payload(self) -> dict[str, object]:
        return {
            "source": self.source,
            "external_id": self.external_id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "url": self.url,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "published_precision": self.published_precision.value,
            "published_raw": self.published_raw,
            "work_mode_hint": self.work_mode_hint,
            "description": self.description,
            "apply_url": self.apply_url,
            "hint_level": self.hint_level,
            "seniority_raw": self.seniority_raw,
        }

    @classmethod
    def from_raw_payload(cls, payload: dict[str, object]) -> RawJob:
        pub_raw = payload.get("published_at")
        published_at = datetime.fromisoformat(str(pub_raw)) if pub_raw else None
        precision_raw = str(payload.get("published_precision") or PublishedPrecision.UNKNOWN.value)
        try:
            precision = PublishedPrecision(precision_raw)
        except ValueError:
            precision = PublishedPrecision.UNKNOWN

        return cls(
            source=str(payload.get("source") or ""),
            external_id=str(payload.get("external_id") or ""),
            title=str(payload.get("title") or ""),
            company=str(payload.get("company") or ""),
            location=str(payload.get("location") or ""),
            url=str(payload.get("url") or ""),
            published_at=published_at,
            published_precision=precision,
            published_raw=str(payload.get("published_raw") or ""),
            work_mode_hint=str(payload.get("work_mode_hint") or ""),
            description=str(payload.get("description") or ""),
            apply_url=str(payload["apply_url"]) if payload.get("apply_url") else None,
            hint_level=str(payload["hint_level"]) if payload.get("hint_level") else None,
            seniority_raw=str(payload.get("seniority_raw") or ""),
        )


@dataclass
class Job:
    source: str
    external_id: str
    title: str
    company: str
    location: str
    work_mode: WorkMode
    level: JobLevel
    url: str
    tweet_text: str
    tech_tags: list[str] = field(default_factory=list)
    apply_url: str | None = None
    published_at: datetime | None = None
    published_precision: PublishedPrecision = PublishedPrecision.UNKNOWN
    published_raw: str = ""
    description_snippet: str = ""
    status: JobStatus = JobStatus.NEW
    state_uf: str = ""
    bronze_job_id: int | None = None
    id: int | None = None
    first_seen_run_id: int | None = None
    first_seen_at: datetime | None = None
    updated_at: datetime | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "source": self.source,
            "external_id": self.external_id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "state_uf": self.state_uf,
            "work_mode": self.work_mode.value,
            "level": self.level.value,
            "tech_tags": self.tech_tags,
            "url": self.url,
            "apply_url": self.apply_url,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "published_precision": self.published_precision.value,
            "published_raw": self.published_raw,
            "description_snippet": self.description_snippet,
            "tweet_text": self.tweet_text,
            "status": self.status.value,
            "bronze_job_id": self.bronze_job_id,
            "first_seen_run_id": self.first_seen_run_id,
            "first_seen_at": self.first_seen_at.isoformat() if self.first_seen_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


@dataclass
class ScanRun:
    started_at: datetime
    window_start: datetime
    window_end: datetime
    window_mode: str
    window_label: str
    sources: list[str]
    status: str = "running"
    is_official: bool = True
    finished_at: datetime | None = None
    total_fetched: int = 0
    total_new: int = 0
    total_duplicates: int = 0
    total_filtered_out: int = 0
    error_message: str | None = None
    id: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "window_start": self.window_start.isoformat(),
            "window_end": self.window_end.isoformat(),
            "window_mode": self.window_mode,
            "window_label": self.window_label,
            "is_official": self.is_official,
            "sources": self.sources,
            "status": self.status,
            "total_fetched": self.total_fetched,
            "total_new": self.total_new,
            "total_duplicates": self.total_duplicates,
            "total_filtered_out": self.total_filtered_out,
            "error_message": self.error_message,
        }
