from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import datetime

from ..config import TZ
from ..models import Job

CSV_HEADERS = (
    "id",
    "source",
    "status",
    "level",
    "work_mode",
    "title",
    "company",
    "location",
    "tech_tags",
    "published_at",
    "url",
    "tweet_text",
)


def export_jobs_to_csv(
    jobs: Sequence[Job],
    *,
    source: str = "all",
    now: datetime | None = None,
) -> tuple[str, str]:
    """Serializa uma lista de vagas para CSV e retorna `(conteudo_csv, nome_arquivo)`."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(CSV_HEADERS)

    for job in jobs:
        writer.writerow(
            [
                job.id,
                job.source,
                job.status.value,
                job.level.value,
                job.work_mode.value,
                job.title,
                job.company,
                job.location,
                ", ".join(job.tech_tags),
                job.published_at.isoformat() if job.published_at else "",
                job.url,
                job.tweet_text,
            ]
        )

    suffix = source if source and source != "all" else "todas"
    timestamp = (now or datetime.now(TZ)).strftime("%Y%m%d_%H%M")
    filename = f"vagas_tech_{suffix}_{timestamp}.csv"
    return output.getvalue(), filename
