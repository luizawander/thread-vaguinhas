from datetime import datetime
from pathlib import Path

from api_helper import call_route

from vagas.config import AppConfig, TZ
from vagas.models import JobStatus, PublishedPrecision, RawJob, ScanWindow
from vagas.scanner import JobScanner
from vagas.sources.base import BaseJobSource
from vagas.storage import JobStorage
from vagas.web.app import JobPatchRequest, create_app


class FakeSource(BaseJobSource):
    name = "linkedin"

    def __init__(self, items: list[RawJob]) -> None:
        self.items = items

    def fetch(self, window: ScanWindow, *, existing_ids=None, on_progress=None) -> list[RawJob]:
        return list(self.items)


def test_scanner_deduplicates_across_tuesday_and_friday_runs(tmp_path: Path):
    db_path = tmp_path / "test.db"
    storage = JobStorage(db_path)
    cfg = AppConfig(db_path=db_path)

    tuesday_now = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
    friday_now = datetime(2026, 12, 11, 10, 30, tzinfo=TZ)

    job1 = RawJob(
        source="linkedin",
        external_id="1001",
        title="Estágio em Desenvolvimento de Software",
        company="Empresa A",
        location="São Paulo, SP (Remoto)",
        url="https://www.linkedin.com/jobs/view/1001",
        published_at=datetime(2026, 12, 7, 14, 0, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
    )
    job_senior = RawJob(
        source="linkedin",
        external_id="1002",
        title="Desenvolvedor Python Sênior",
        company="Empresa B",
        location="Brasil",
        url="https://www.linkedin.com/jobs/view/1002",
        published_at=datetime(2026, 12, 7, 15, 0, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
    )

    scanner1 = JobScanner(storage=storage, config=cfg, sources=[FakeSource([job1, job_senior])])
    run1 = scanner1.run_scan(mode="auto", now=tuesday_now)
    assert run1.total_new == 1
    assert run1.total_filtered_out == 1

    # Na sexta, job1 reaparece no retorno do LinkedIn e entra job2 novo
    job2 = RawJob(
        source="linkedin",
        external_id="1003",
        title="Desenvolvedor Frontend Júnior",
        company="Empresa C",
        location="Belo Horizonte, MG (Híbrido)",
        url="https://www.linkedin.com/jobs/view/1003",
        published_at=datetime(2026, 12, 10, 9, 0, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
    )
    scanner2 = JobScanner(storage=storage, config=cfg, sources=[FakeSource([job1, job2])])
    run2 = scanner2.run_scan(mode="auto", now=friday_now)

    assert run2.window_start == tuesday_now
    assert run2.window_end == friday_now
    assert run2.total_new == 1
    assert run2.total_duplicates == 1

    # Valida rotas da API FastAPI sobre o mesmo banco (com resolução de Depends e validação de response_model)
    app = create_app(cfg)

    payload = call_route(app, "GET", "/api/jobs", limit=200)
    assert payload["count"] == 2

    job_id = payload["jobs"][0]["id"]
    patched = call_route(
        app,
        "PATCH",
        "/api/jobs/{job_id}",
        job_id=job_id,
        payload=JobPatchRequest(status=JobStatus.APPROVED),
    )
    assert patched["job"]["status"] == "approved"

    preview = call_route(app, "GET", "/api/window/preview", mode="auto", custom_hours=None, source="linkedin")
    assert preview["last_official_run"]["id"] == run2.id
