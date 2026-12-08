from datetime import date, datetime, timedelta
from pathlib import Path

from api_helper import call_route

from vagas.config import AppConfig, DEFAULT_INITIAL_LOOKBACK_HOURS, IndeedSearchQuery, TZ
from vagas.models import PublishedPrecision, WorkMode
from vagas.scanner import JobScanner
from vagas.schedule_window import compute_scan_window
from vagas.sources.indeed import IndeedJobSource, record_to_raw_job
from vagas.storage import JobStorage
from vagas.web.app import create_app


def test_indeed_record_to_raw_job():
    raw = record_to_raw_job(
        {
            "id": "in-abc123",
            "title": "Estágio em Engenharia de Dados",
            "company": "Empresa Tech",
            "location": "São Paulo, SP, Brazil",
            "job_url": "https://br.indeed.com/viewjob?jk=abc123",
            "job_url_direct": "https://empresa.com/vagas/1",
            "is_remote": True,
            "work_from_home_type": "Remote",
            "job_type": "internship",
            "date_posted": date(2026, 12, 6),
            "description": "Atuação com Python, SQL e Airflow.",
        },
        hint_level="estagio",
    )
    assert raw is not None
    assert raw.source == "indeed"
    assert raw.external_id == "in-abc123"
    assert raw.published_precision == PublishedPrecision.DATE
    assert "remoto" in raw.work_mode_hint
    assert raw.seniority_raw == "Internship"


def test_indeed_source_and_independent_windows(tmp_path: Path):
    db_path = tmp_path / "multi.db"
    storage = JobStorage(db_path)

    fake_records = [
        {
            "id": "in-101",
            "title": "Desenvolvedor Backend Júnior (Python)",
            "company": "Startup BR",
            "location": "Remoto, Brazil",
            "job_url": "https://br.indeed.com/viewjob?jk=101",
            "is_remote": True,
            "date_posted": date(2026, 12, 6),
            "description": "Vaga remota com Python, FastAPI e SQL.",
        },
        {
            "id": "in-102",
            "title": "Desenvolvedor Python Sênior",
            "company": "Startup BR",
            "location": "Remoto, Brazil",
            "job_url": "https://br.indeed.com/viewjob?jk=102",
            "is_remote": True,
            "date_posted": date(2026, 12, 6),
            "description": "Senioridade avançada.",
        },
    ]

    def fake_scraper(**kwargs):
        return fake_records

    cfg = AppConfig(
        db_path=db_path,
        indeed_queries=(IndeedSearchQuery("desenvolvedor junior", "junior"),),
        indeed_request_delay_sec=0.0,
    )
    indeed_source = IndeedJobSource(config=cfg, scraper_fn=fake_scraper)
    scanner = JobScanner(storage=storage, config=cfg, sources=[indeed_source])

    monday = datetime(2026, 12, 7, 15, 0, tzinfo=TZ)
    run = scanner.run_scan(mode="auto", source_names=["indeed"], now=monday)
    assert run.total_new == 1
    assert run.total_filtered_out == 1

    # Janela do LinkedIn continua independente (sem busca oficial anterior -> últimas 72h)
    check_time = datetime(2026, 12, 7, 16, 0, tzinfo=TZ)
    win_linkedin = scanner.preview_window(mode="auto", source="linkedin", now=check_time)
    win_indeed = scanner.preview_window(mode="auto", source="indeed", now=check_time)
    assert win_indeed.start == monday
    assert win_linkedin.start == check_time - timedelta(hours=DEFAULT_INITIAL_LOOKBACK_HOURS)

    jobs = storage.list_jobs(source="indeed")
    assert len(jobs) == 1
    assert jobs[0].work_mode == WorkMode.REMOTO
    assert jobs[0].source == "indeed"

    # Valida endpoint /api/sources
    app = create_app(cfg)
    res = call_route(app, "GET", "/api/sources")
    ids = [s["id"] for s in res["sources"]]
    assert "linkedin" in ids
    assert "indeed" in ids
    indeed_meta = next(s for s in res["sources"] if s["id"] == "indeed")
    assert indeed_meta["counts"]["total"] == 1
