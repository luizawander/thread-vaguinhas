from datetime import datetime
from pathlib import Path

from api_helper import call_route

from vagas.config import AppConfig, TZ
from vagas.models import PublishedPrecision, WorkMode
from vagas.scanner import JobScanner
from vagas.sources.inhire import (
    InHireJobSource,
    enrich_inhire_job_from_detail,
    extract_inhire_slug,
    parse_inhire_list_item,
)
from vagas.storage import JobStorage
from vagas.web.app import create_app


def test_extract_inhire_slug():
    assert extract_inhire_slug("contabilizei") == "contabilizei"
    assert extract_inhire_slug("https://Contabilizei.inhire.app/vagas") == "contabilizei"
    assert extract_inhire_slug("https://radix.inhire.app/vagas/123/dev") == "radix"
    assert extract_inhire_slug("   ") == ""
    assert extract_inhire_slug("invalido com espaco") == ""


def test_parse_and_enrich_inhire_job():
    item = {
        "jobId": "abc-123",
        "displayName": "Estágio em Engenharia de Dados",
        "status": "published",
        "workplaceType": "Remote",
        "location": "São Paulo, SP, BR",
    }
    raw = parse_inhire_list_item("radix", "Radix", item)
    assert raw is not None
    assert raw.source == "inhire"
    assert raw.external_id == "radix:abc-123"
    assert raw.work_mode_hint == "remoto"
    assert raw.url.startswith("https://radix.inhire.app/vagas/abc-123/")

    detail = {
        "description": "<p>Vaga para atuar com Python, SQL, Spark e AWS.</p>",
        "lastPublishedAt": "2026-12-06T14:30:00.000Z",
        "contractType": ["Estágio"],
        "workplaceType": "Remote",
        "jobBoardsData": {
            "indeed": {"jobUrl": "https://radix.inhire.app/vagas/abc-123/estagio-dados?source=indeed"}
        },
    }
    enriched = enrich_inhire_job_from_detail(raw, detail)
    assert enriched.published_precision == PublishedPrecision.EXACT
    assert enriched.published_at is not None
    assert "Python" in enriched.description
    assert enriched.seniority_raw == "Internship"
    assert enriched.url == "https://radix.inhire.app/vagas/abc-123/estagio-dados"


def test_inhire_tenant_storage_and_api(tmp_path: Path):
    db_path = tmp_path / "inhire.db"
    cfg = AppConfig(db_path=db_path)
    storage = JobStorage(db_path)

    # Seed inicial deve existir automaticamente
    tenants = storage.list_inhire_tenants()
    slugs = [t["slug"] for t in tenants]
    assert "radix" in slugs
    assert "contabilizei" in slugs

    # Upsert e delete
    storage.upsert_inhire_tenant("minha-startup", "Minha Startup")
    assert any(t["slug"] == "minha-startup" for t in storage.list_inhire_tenants())
    assert storage.delete_inhire_tenant("minha-startup") is True

    # Verifica que /api/sources inclui inhire junto com linkedin e indeed
    app = create_app(cfg)
    res = call_route(app, "GET", "/api/sources")
    ids = [s["id"] for s in res["sources"]]
    assert ids == ["linkedin", "indeed", "inhire"]
