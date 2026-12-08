from __future__ import annotations

from datetime import datetime
from pathlib import Path

import httpx
import pytest
from api_helper import call_route
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError

from vagas import filters, text_utils, tweet_formatter
from vagas.config import AppConfig, IndeedSearchQuery, TZ
from vagas.models import Job, JobLevel, JobStatus, RawJob, ScanWindow, WorkMode
from vagas.scanner import JobScanner
from vagas.services import (
    BackgroundScanService,
    ScanAlreadyRunningError,
    ScanTriggerParams,
    UnknownSourcesError,
    export_jobs_to_csv,
)
from vagas.sources.base import BaseJobSource
from vagas.sources.indeed import IndeedJobSource
from vagas.sources.inhire import InHireJobSource
from vagas.sources.protocols import InHireTenantReader
from vagas.sources.registry import SourceContext, SourceRegistry, build_default_registry
from vagas.storage import JobStorage
from vagas.web.app import ScanRequest, create_app
from vagas.web.state import ScanStateManager


class _FakeTenantReader:
    def __init__(self, slugs: list[str]) -> None:
        self._slugs = slugs

    def list_inhire_tenants(self, enabled_only: bool = False) -> list[dict[str, object]]:
        return [{"slug": s, "display_name": s, "enabled": True, "created_at": ""} for s in self._slugs]


class _CustomDummySource(BaseJobSource):
    name = "gupy"
    display_name = "Gupy"
    description = "Fonte de teste"
    badge_text = "GP"
    accent_color = "#111111"

    def fetch(self, window: ScanWindow, *, existing_ids=None, on_progress=None) -> list[RawJob]:
        return []


def test_text_utils_is_single_source_of_truth():
    assert filters.normalize_text is text_utils.normalize_text
    assert not hasattr(tweet_formatter, "_norm")
    assert text_utils.normalize_text("  São  Paulo  ") == "sao paulo"
    assert text_utils.slugify("Estágio em Engenharia de Dados!") == "estagio-em-engenharia-de-dados"


def test_app_config_with_scan_overrides_uses_replace_without_losing_fields(tmp_path: Path):
    base = AppConfig(
        db_path=tmp_path / "custom.db",
        default_hashtags=("#Custom",),
        extra_keywords_blacklist=("venda",),
        inhire_max_workers=4,
    )
    updated = base.with_scan_overrides(pages_per_query=4, fetch_details=False)

    assert updated is not base
    assert updated.linkedin_pages_per_query == 4
    assert updated.indeed_pages_per_query == 4
    assert updated.linkedin_fetch_details is False
    # Campos não sobrescritos permanecem intactos
    assert updated.db_path == base.db_path
    assert updated.default_hashtags == ("#Custom",)
    assert updated.extra_keywords_blacklist == ("venda",)
    assert updated.inhire_max_workers == 4


def test_indeed_source_uses_its_own_pages_config_not_linkedin():
    captured_kwargs: list[dict[str, object]] = []

    def fake_scraper(**kwargs):
        captured_kwargs.append(kwargs)
        return []

    cfg = AppConfig(
        linkedin_pages_per_query=5,
        indeed_pages_per_query=2,
        indeed_results_per_page=15,
        indeed_queries=(IndeedSearchQuery("desenvolvedor junior", "junior"),),
        indeed_request_delay_sec=0.0,
    )
    src = IndeedJobSource(config=cfg, scraper_fn=fake_scraper)
    win = ScanWindow(
        start=datetime(2026, 12, 6, 9, 0, tzinfo=TZ),
        end=datetime(2026, 12, 7, 9, 0, tzinfo=TZ),
        mode="custom",
        label="test",
    )
    src.fetch(win)

    assert len(captured_kwargs) == 1
    assert captured_kwargs[0]["results_wanted"] == 30  # 15 * 2 (não 15 * 5)


def test_inhire_source_decoupled_from_job_storage_via_protocol_and_callback():
    reader = _FakeTenantReader(["acme"])
    assert isinstance(reader, InHireTenantReader)
    resolved: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/pages"):
            return httpx.Response(
                200,
                json={
                    "tenantName": "Acme Corp",
                    "jobsPage": [
                        {
                            "jobId": "job-1",
                            "displayName": "Estágio em Engenharia de Software",
                            "status": "published",
                            "workplaceType": "Remote",
                            "location": "Brasil",
                        }
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "description": "<p>Python e SQL</p>",
                "lastPublishedAt": "2026-12-07T10:00:00.000Z",
                "contractType": ["Estágio"],
            },
        )

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        src = InHireJobSource(
            config=AppConfig(inhire_max_workers=1),
            tenant_reader=reader,
            on_tenant_resolved=lambda slug, name: resolved.append((slug, name)),
            client=client,
        )
        win = ScanWindow(
            start=datetime(2026, 12, 6, 9, 0, tzinfo=TZ),
            end=datetime(2026, 12, 7, 12, 0, tzinfo=TZ),
            mode="custom",
            label="test",
        )
        jobs = src.fetch(win)

    assert len(jobs) == 1
    assert jobs[0].company == "Acme Corp"
    assert resolved == [("acme", "Acme Corp")]


def test_source_registry_extensibility_and_scanner_integration(tmp_path: Path):
    registry = build_default_registry()
    assert registry.names() == ("linkedin", "indeed", "inhire")
    assert registry.cli_choices(include_all=True) == ("all", "linkedin", "indeed", "inhire")

    registry.register("gupy", lambda ctx: _CustomDummySource())
    assert "gupy" in registry.names()

    cfg = AppConfig(db_path=tmp_path / "reg.db")
    scanner = JobScanner(storage=JobStorage(cfg.db_path), config=cfg, registry=registry)
    assert [m["id"] for m in scanner.list_sources_metadata()] == [
        "linkedin",
        "indeed",
        "inhire",
        "gupy",
    ]

    with pytest.raises(ValueError, match="Fonte desconhecida"):
        registry.build("nao_existe", SourceContext(config=cfg))


def test_web_api_typed_openapi_schemas_and_validation(tmp_path: Path):
    cfg = AppConfig(db_path=tmp_path / "api.db")
    app = create_app(cfg)

    # Health, stats, runs, thread preview e exportação CSV via DI + response_model
    assert call_route(app, "GET", "/api/health") == {"status": "ok"}
    stats = call_route(app, "GET", "/api/stats")
    assert stats["source"] == "all"
    assert stats["scan"]["running"] is False

    runs = call_route(app, "GET", "/api/runs")
    assert runs == {"runs": []}

    thread = call_route(app, "GET", "/api/thread/preview")
    assert thread["total_jobs"] == 0

    tenants = call_route(app, "GET", "/api/inhire/tenants")
    assert tenants["count"] == len(tenants["tenants"])
    assert tenants["count"] > 0

    csv_resp = call_route(app, "GET", "/api/jobs/export.csv")
    assert "text/csv" in csv_resp.media_type

    # Validação de fonte desconhecida no /api/scan via SourceRegistry
    with pytest.raises(HTTPException) as exc_info:
        call_route(app, "POST", "/api/scan", payload=ScanRequest(sources=["fonte_invalida"]))
    assert exc_info.value.status_code == 400

    # OpenAPI deve conter schemas tipados de resposta para as rotas principais
    openapi = app.openapi()
    schemas = openapi["components"]["schemas"]
    for expected in (
        "HealthResponse",
        "SourcesListResponse",
        "WindowPreviewResponse",
        "StatsResponse",
        "ScanRunListResponse",
        "ScanStatusSchema",
        "TriggerScanResponse",
        "JobListResponse",
        "JobSingleResponse",
        "ThreadPreviewResponse",
        "InHireTenantListResponse",
    ):
        assert expected in schemas


def test_read_endpoints_reject_unknown_source_consistently(tmp_path: Path):
    cfg = AppConfig(db_path=tmp_path / "validation.db")
    app = create_app(cfg)

    read_paths = (
        "/api/window/preview",
        "/api/stats",
        "/api/runs",
        "/api/jobs",
        "/api/jobs/export.csv",
        "/api/thread/preview",
    )
    for path in read_paths:
        with pytest.raises(HTTPException) as exc_info:
            call_route(app, "GET", path, source="fonte_inexistente")
        assert exc_info.value.status_code == 400, f"Esperava 400 em {path}"

    # Também valida constraints de Query (ex.: limit fora do intervalo)
    with pytest.raises(RequestValidationError):
        call_route(app, "GET", "/api/runs", limit=500)


def test_scanner_instantiates_only_selected_sources_lazily(tmp_path: Path):
    built: list[str] = []

    class _NamedSource(BaseJobSource):
        def __init__(self, source_name: str) -> None:
            self.name = source_name
            self.display_name = source_name.title()

        def fetch(self, window: ScanWindow, *, existing_ids=None, on_progress=None) -> list[RawJob]:
            return []

    registry = SourceRegistry()
    for name in ("alpha", "beta", "gamma"):
        registry.register(
            name,
            lambda ctx, n=name: (built.append(n) or _NamedSource(n)),
        )

    cfg = AppConfig(db_path=tmp_path / "lazy.db")
    scanner = JobScanner(storage=JobStorage(cfg.db_path), config=cfg, registry=registry)
    # Nenhuma fonte deve ter sido instanciada apenas ao criar o JobScanner
    assert built == []

    scanner.run_scan(
        mode="custom",
        custom_hours=24,
        source_names=["beta"],
        now=datetime(2026, 12, 7, 12, 0, tzinfo=TZ),
    )
    assert built == ["beta"]


def test_export_service_and_background_scan_service_without_http(tmp_path: Path):
    # 1. CSV export service puro
    job = Job(
        id=42,
        source="linkedin",
        external_id="ext-42",
        title="Estágio em Python",
        company="Acme",
        location="São Paulo, SP",
        work_mode=WorkMode.REMOTO,
        level=JobLevel.ESTAGIO,
        tech_tags=["Python", "SQL"],
        url="https://example.com/42",
        tweet_text="Acme\nEstágio em Python - Remoto\nhttps://example.com/42",
        status=JobStatus.APPROVED,
    )
    csv_text, filename = export_jobs_to_csv(
        [job],
        source="linkedin",
        now=datetime(2026, 12, 7, 17, 30, tzinfo=TZ),
    )
    assert filename == "vagas_tech_linkedin_20261207_1730.csv"
    assert "Estágio em Python" in csv_text
    assert "Python, SQL" in csv_text

    # 2. BackgroundScanService puro (com executor síncrono injetado)
    registry = SourceRegistry()
    registry.register("dummy", lambda ctx: _CustomDummySource())
    cfg = AppConfig(db_path=tmp_path / "svc.db")
    storage = JobStorage(cfg.db_path)
    state = ScanStateManager()

    # Executa worker de forma síncrona no teste para validar ciclo completo sem corrida de thread
    service = BackgroundScanService(
        config=cfg,
        storage=storage,
        scan_state=state,
        registry=registry,
        thread_starter=lambda fn: fn(),
    )

    with pytest.raises(UnknownSourcesError):
        service.trigger(ScanTriggerParams(sources=["invalida"]))

    snapshot = service.trigger(ScanTriggerParams(sources=["dummy"], mode="custom", custom_hours=12))
    assert snapshot.running is False
    assert snapshot.last_error is None
    assert snapshot.last_run_id is not None

    # Simula varredura em andamento para garantir proteção contra concorrência
    assert state.start("Em execução...", ["dummy"]) is True
    with pytest.raises(ScanAlreadyRunningError):
        service.trigger(ScanTriggerParams(sources=["dummy"]))
    state.finish()
