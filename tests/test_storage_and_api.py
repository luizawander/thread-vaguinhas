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


def test_scanner_deduplicates_across_consecutive_runs(tmp_path: Path):
    db_path = tmp_path / "test.db"
    storage = JobStorage(db_path)
    cfg = AppConfig(db_path=db_path)

    first_run_now = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
    second_run_now = datetime(2026, 12, 11, 10, 30, tzinfo=TZ)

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
    run1 = scanner1.run_scan(mode="auto", now=first_run_now)
    assert run1.total_new == 1
    assert run1.total_filtered_out == 1

    # Na execução seguinte, job1 reaparece no retorno do LinkedIn e entra job2 novo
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
    run2 = scanner2.run_scan(mode="auto", now=second_run_now)

    assert run2.window_start == first_run_now
    assert run2.window_end == second_run_now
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

    # Thread com aprovadas tem 1 vaga; após limpar aprovações, fica vazia
    thread_before = call_route(app, "GET", "/api/thread/preview", status="approved", source="linkedin")
    assert thread_before["total_jobs"] == 1

    cleared = call_route(app, "POST", "/api/jobs/clear-approved", source="linkedin")
    assert cleared == {"cleared_count": 1, "source": "linkedin"}

    thread_after = call_route(app, "GET", "/api/thread/preview", status="approved", source="linkedin")
    assert thread_after["total_jobs"] == 0

    # Limpar todas as vagas coletadas da fonte via DELETE /api/jobs
    deleted = call_route(app, "DELETE", "/api/jobs", source="linkedin")
    assert deleted == {"deleted_count": 2, "source": "linkedin"}
    assert call_route(app, "GET", "/api/jobs", source="linkedin")["count"] == 0


class NamedFakeSource(BaseJobSource):
    def __init__(self, source_name: str, items: list[RawJob]) -> None:
        self.name = source_name
        self.items = items

    def fetch(self, window: ScanWindow, *, existing_ids=None, on_progress=None) -> list[RawJob]:
        return list(self.items)


def test_cross_source_fingerprint_deduplication_and_wal(tmp_path: Path):
    db_path = tmp_path / "cross.db"
    storage = JobStorage(db_path)
    cfg = AppConfig(db_path=db_path)

    # Verifica modo WAL ativo no SQLite
    with storage._connect() as conn:
        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert str(journal).lower() == "wal"

    now = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
    job_indeed = RawJob(
        source="indeed",
        external_id="in-999",
        title="Pessoa Analista de Dados Júnior",
        company="AMcom Ltda",
        location="Remoto, Brazil",
        url="https://br.indeed.com/viewjob?jk=999",
        published_at=datetime(2026, 12, 7, 12, 0, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
    )
    job_inhire_same = RawJob(
        source="inhire",
        external_id="amcom:uuid-999",
        title="Pessoa Analista de Dados Junior",  # sem acento, empresa sem Ltda
        company="AMcom",
        location="BR",
        url="https://amcom.inhire.app/vagas/uuid-999/dados",
        published_at=datetime(2026, 12, 7, 12, 0, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
    )

    scanner = JobScanner(
        storage=storage,
        config=cfg,
        sources=[
            NamedFakeSource("indeed", [job_indeed]),
            NamedFakeSource("inhire", [job_inhire_same]),
        ],
    )
    run = scanner.run_scan(mode="auto", now=now)
    assert run.total_fetched == 2
    assert run.total_new == 1
    assert run.total_duplicates == 1

    ext_ids = storage.list_external_ids_by_source()
    assert ext_ids == {"indeed": {"in-999"}}
