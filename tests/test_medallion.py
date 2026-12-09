from datetime import datetime
from pathlib import Path

from api_helper import call_route

from vagas.config import AppConfig, TZ
from vagas.models import BronzeProcessingStatus, PublishedPrecision, RawJob, ScanWindow
from vagas.scanner import JobScanner
from vagas.sources.base import BaseJobSource
from vagas.storage import JobStorage
from vagas.web.app import create_app


class StaticSource(BaseJobSource):
    def __init__(self, name: str, items: list[RawJob]) -> None:
        self.name = name
        self.items = items

    def fetch(self, window: ScanWindow, *, existing_ids=None, on_progress=None) -> list[RawJob]:
        return list(self.items)


def test_medallion_bronze_silver_gold_lineage_and_funnel(tmp_path: Path):
    db_path = tmp_path / "medallion.db"
    storage = JobStorage(db_path)
    cfg = AppConfig(db_path=db_path)
    now = datetime(2026, 12, 8, 12, 0, tzinfo=TZ)

    raw_items = [
        # 1. Aceita (Remoto -> state_uf vazio)
        RawJob(
            source="linkedin",
            external_id="li-1",
            title="Estágio em Engenharia de Dados",
            company="Nubank",
            location="São Paulo, SP (Remoto)",
            url="https://www.linkedin.com/jobs/view/1",
            published_at=datetime(2026, 12, 7, 15, 0, tzinfo=TZ),
            published_precision=PublishedPrecision.EXACT,
        ),
        # 2. Aceita (Presencial -> state_uf = PR)
        RawJob(
            source="linkedin",
            external_id="li-2",
            title="Desenvolvedor Python Júnior",
            company="Contabilizei",
            location="Curitiba, PR",
            url="https://www.linkedin.com/jobs/view/2",
            published_at=datetime(2026, 12, 7, 16, 0, tzinfo=TZ),
            published_precision=PublishedPrecision.EXACT,
            work_mode_hint="presencial",
        ),
        # 3. Rejeitada por senioridade (wrong_level)
        RawJob(
            source="linkedin",
            external_id="li-3",
            title="Engenheiro de Dados Sênior",
            company="Empresa X",
            location="Brasil",
            url="https://www.linkedin.com/jobs/view/3",
            published_at=datetime(2026, 12, 7, 16, 0, tzinfo=TZ),
            published_precision=PublishedPrecision.EXACT,
        ),
        # 4. Rejeitada por área não-tech (non_tech)
        RawJob(
            source="linkedin",
            external_id="li-4",
            title="Analista Administrativo Júnior",
            company="Empresa Y",
            location="São Paulo, SP",
            url="https://www.linkedin.com/jobs/view/4",
            published_at=datetime(2026, 12, 7, 16, 0, tzinfo=TZ),
            published_precision=PublishedPrecision.EXACT,
        ),
        # 5. Rejeitada por janela temporal (out_of_window)
        RawJob(
            source="linkedin",
            external_id="li-5",
            title="Estágio em QA e Automação",
            company="Empresa Z",
            location="Belo Horizonte, MG",
            url="https://www.linkedin.com/jobs/view/5",
            published_at=datetime(2026, 11, 20, 10, 0, tzinfo=TZ),
            published_precision=PublishedPrecision.EXACT,
        ),
    ]

    # 6. Duplicata cross-source no Indeed (mesma vaga da Nubank)
    indeed_dup = RawJob(
        source="indeed",
        external_id="in-dup-1",
        title="Estagio em Engenharia de Dados",
        company="Nubank Ltda",
        location="Remoto, Brazil",
        url="https://br.indeed.com/viewjob?jk=dup1",
        published_at=datetime(2026, 12, 7, 15, 30, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
    )

    scanner = JobScanner(
        storage=storage,
        config=cfg,
        sources=[
            StaticSource("linkedin", raw_items),
            StaticSource("indeed", [indeed_dup]),
        ],
    )
    run = scanner.run_scan(mode="auto", now=now)
    assert run.total_fetched == 6
    assert run.total_new == 2
    assert run.total_duplicates == 1
    assert run.total_filtered_out == 3

    # Verifica Camada Bronze (100% dos 6 registros brutos preservados com motivo)
    bronze = storage.list_bronze_records()
    assert len(bronze) == 6
    status_by_ext = {r["external_id"]: r["processing_status"] for r in bronze}
    assert status_by_ext == {
        "li-1": BronzeProcessingStatus.ACCEPTED.value,
        "li-2": BronzeProcessingStatus.ACCEPTED.value,
        "li-3": BronzeProcessingStatus.WRONG_LEVEL.value,
        "li-4": BronzeProcessingStatus.NON_TECH.value,
        "li-5": BronzeProcessingStatus.OUT_OF_WINDOW.value,
        "in-dup-1": BronzeProcessingStatus.DUPLICATE_CROSS_SOURCE.value,
    }

    # Verifica linhagem Bronze -> Silver e state_uf
    silver_jobs = storage.list_jobs()
    assert len(silver_jobs) == 2
    by_ext = {j.external_id: j for j in silver_jobs}
    assert by_ext["li-1"].bronze_job_id is not None
    assert by_ext["li-1"].state_uf == ""  # Remoto não grava UF
    assert by_ext["li-2"].bronze_job_id is not None
    assert by_ext["li-2"].state_uf == "PR"

    # Verifica API /api/medallion/summary (lê views Gold reais)
    app = create_app(cfg)
    summary = call_route(app, "GET", "/api/medallion/summary", source="all")
    assert summary["bronze"]["total"] == 6
    assert summary["silver"]["total"] == 2
    assert summary["silver"]["with_bronze_lineage"] == 2
    assert summary["gold"]["thread_ready_jobs"] == 2

    li_funnel = next(r for r in summary["gold"]["quality_funnel"] if r["source"] == "linkedin")
    assert li_funnel["bronze_total"] == 5
    assert li_funnel["accepted"] == 2
    assert li_funnel["wrong_level"] == 1
    assert li_funnel["non_tech"] == 1
    assert li_funnel["out_of_window"] == 1
    assert li_funnel["yield_rate_pct"] == 40.0

    in_funnel = next(r for r in summary["gold"]["quality_funnel"] if r["source"] == "indeed")
    assert in_funnel["duplicate_cross_source"] == 1


def test_medallion_offline_reprocess_from_bronze(tmp_path: Path):
    db_path = tmp_path / "reprocess.db"
    storage = JobStorage(db_path)
    cfg = AppConfig(db_path=db_path)
    now = datetime(2026, 12, 8, 12, 0, tzinfo=TZ)

    # Vaga tech boa, porém originalmente fora da janela (salva na Bronze como out_of_window)
    old_tech_job = RawJob(
        source="linkedin",
        external_id="li-old-1",
        title="Estágio em Inteligência Artificial",
        company="Startup AI",
        location="São Paulo, SP",
        url="https://www.linkedin.com/jobs/view/99",
        published_at=datetime(2026, 11, 15, 10, 0, tzinfo=TZ),
        published_precision=PublishedPrecision.EXACT,
        description="Atuação com Python, LLM e MLOps.",
    )

    scanner = JobScanner(
        storage=storage,
        config=cfg,
        sources=[StaticSource("linkedin", [old_tech_job])],
    )
    run = scanner.run_scan(mode="auto", now=now)
    assert run.total_new == 0
    assert run.total_filtered_out == 1
    assert len(storage.list_jobs()) == 0
    assert len(storage.list_bronze_records()) == 1

    # Reprocessamento offline via API promove a vaga da Bronze -> Silver sem refazer scraping
    app = create_app(cfg)
    result = call_route(app, "POST", "/api/medallion/reprocess", source="linkedin")
    assert result["bronze_scanned"] == 1
    assert result["promoted_to_silver"] == 1

    silver_jobs = storage.list_jobs()
    assert len(silver_jobs) == 1
    assert silver_jobs[0].external_id == "li-old-1"
    assert silver_jobs[0].bronze_job_id is not None
    assert silver_jobs[0].state_uf == "SP"
