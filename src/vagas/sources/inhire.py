from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import re
from collections.abc import Callable
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import httpx

from ..config import AppConfig, TZ
from ..filters import classify_level, is_tech_job
from ..models import PublishedPrecision, RawJob, ScanWindow
from ..schedule_window import ensure_tz
from ..text_utils import normalize_text, slugify
from .base import BaseJobSource
from .protocols import InHireTenantReader

logger = logging.getLogger(__name__)

INHIRE_API_URL = "https://api.inhire.app/job-posts/public/pages"
INHIRE_DETAIL_URL = "https://api.inhire.app/job-posts/public/pages/{job_id}"

TENANT_URL_RE = re.compile(r"https?://([a-z0-9-]+)\.inhire\.app", re.I)
VALID_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")


def extract_inhire_slug(raw_input: str) -> str:
    """Extrai o slug do tenant tanto de 'contabilizei' quanto de 'https://contabilizei.inhire.app/vagas'."""
    text = (raw_input or "").strip().lower()
    if not text:
        return ""
    m = TENANT_URL_RE.search(text)
    if m:
        slug = m.group(1).lower()
    else:
        slug = text.replace(".inhire.app", "").split("/")[0].strip()
    return slug if VALID_SLUG_RE.match(slug) else ""


def normalize_tenant_slug(raw_input: str) -> str:
    slug = extract_inhire_slug(raw_input)
    if not slug:
        raise ValueError(f"Slug inválido para InHire: '{raw_input}'. Use ex.: 'contabilizei' ou a URL .inhire.app.")
    return slug


def slugify_title(title: str) -> str:
    return slugify(title, max_length=80, fallback="vaga")


def _strip_html(html_text: str) -> str:
    if not html_text:
        return ""
    if "<" not in html_text:
        return re.sub(r"\s+", " ", html_text).strip()
    return BeautifulSoup(html_text, "lxml").get_text(" ", strip=True)


def _parse_iso_datetime(value: Any, tz: ZoneInfo = TZ) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        return ensure_tz(dt, tz)
    except ValueError:
        return None


def _map_workplace_type(workplace: Any) -> str:
    txt = str(workplace or "").strip().lower()
    if "remote" in txt or "remot" in txt:
        return "remoto"
    if "hybrid" in txt or "hibrid" in txt or "híbrid" in txt:
        return "hibrido"
    if "on-site" in txt or "onsite" in txt or "presencial" in txt:
        return "presencial"
    return ""


def parse_inhire_list_item(
    tenant_slug: str,
    tenant_name: str,
    item: dict[str, Any],
) -> RawJob | None:
    if str(item.get("status", "published")).lower() != "published":
        return None

    job_id = str(item.get("jobId") or item.get("id") or "").strip()
    title = re.sub(r"\s+", " ", str(item.get("displayName") or item.get("title") or "")).strip()
    if not job_id or not title:
        return None

    location = str(item.get("location") or "Brasil").strip() or "Brasil"
    work_mode_hint = _map_workplace_type(item.get("workplaceType"))
    url = f"https://{tenant_slug}.inhire.app/vagas/{job_id}/{slugify_title(title)}"

    return RawJob(
        source="inhire",
        external_id=f"{tenant_slug}:{job_id}",
        title=title,
        company=tenant_name or tenant_slug,
        location=location,
        url=url,
        work_mode_hint=work_mode_hint,
    )


def enrich_inhire_job_from_detail(
    raw_job: RawJob,
    detail: dict[str, Any],
    tz: ZoneInfo = TZ,
) -> RawJob:
    desc_html = str(detail.get("description") or "")
    if desc_html:
        raw_job.description = _strip_html(desc_html)

    # Prioriza lastPublishedAt (quando republicada) ou publishedAt ou createdAt
    for key in ("lastPublishedAt", "publishedAt", "createdAt"):
        parsed = _parse_iso_datetime(detail.get(key), tz=tz)
        if parsed is not None:
            raw_job.published_at = parsed
            raw_job.published_precision = PublishedPrecision.EXACT
            raw_job.published_raw = parsed.strftime("%d/%m/%Y %H:%M")
            break

    workplace = _map_workplace_type(detail.get("workplaceType"))
    if workplace:
        raw_job.work_mode_hint = workplace

    contract_types = detail.get("contractType") or []
    if isinstance(contract_types, list):
        joined = normalize_text(" ".join(str(c) for c in contract_types))
        if "estag" in joined or "intern" in joined:
            raw_job.seniority_raw = "Internship"

    # Aproveita URL oficial do jobBoardsData se existir (sem ?source=...)
    boards = detail.get("jobBoardsData")
    if isinstance(boards, dict):
        for board_info in boards.values():
            if isinstance(board_info, dict) and board_info.get("jobUrl"):
                clean_url = str(board_info["jobUrl"]).split("?")[0]
                if clean_url.startswith("http"):
                    raw_job.url = clean_url
                    break

    return raw_job


def validate_inhire_tenant(slug: str, timeout: float = 10.0) -> tuple[bool, str, int]:
    """Valida se o tenant existe na API pública do InHire e retorna (ok, tenantName, qtd_vagas)."""
    clean_slug = normalize_tenant_slug(slug)
    try:
        resp = httpx.get(
            INHIRE_API_URL,
            headers={"X-Tenant": clean_slug, "Accept": "application/json"},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return False, clean_slug, 0
        data = resp.json()
        if not isinstance(data, dict) or "jobsPage" not in data:
            return False, clean_slug, 0
        name = str(data.get("tenantName") or clean_slug).strip() or clean_slug
        jobs = data.get("jobsPage") or []
        return True, name, len(jobs) if isinstance(jobs, list) else 0
    except Exception:
        return False, clean_slug, 0


class InHireJobSource(BaseJobSource):
    name = "inhire"
    display_name = "InHire"
    description = "API pública multi-empresas do InHire · 40+ empresas tech do Brasil"
    badge_text = "IH"
    accent_color = "#00b894"

    def __init__(
        self,
        config: AppConfig | None = None,
        tenant_reader: InHireTenantReader | None = None,
        on_tenant_resolved: Callable[[str, str], object] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self._tenant_reader = tenant_reader
        self._on_tenant_resolved = on_tenant_resolved
        self._external_client = client

    def _get_tenant_slugs(self) -> list[str]:
        if self._tenant_reader is not None:
            tenants = self._tenant_reader.list_inhire_tenants(enabled_only=True)
            if tenants:
                return [str(t["slug"]) for t in tenants]
        return list(self.config.inhire_tenants)

    def _fetch_tenant_page(self, client: httpx.Client, slug: str) -> tuple[str, str, list[RawJob]]:
        try:
            resp = client.get(
                INHIRE_API_URL,
                headers={"X-Tenant": slug, "Accept": "application/json"},
                timeout=12.0,
            )
            if resp.status_code != 200:
                return slug, slug, []
            data = resp.json()
            if not isinstance(data, dict):
                return slug, slug, []
            tenant_name = str(data.get("tenantName") or slug).strip() or slug
            items = data.get("jobsPage") or []
            if not isinstance(items, list):
                return slug, tenant_name, []
            parsed: list[RawJob] = []
            for item in items:
                if isinstance(item, dict):
                    raw = parse_inhire_list_item(slug, tenant_name, item)
                    if raw is not None:
                        parsed.append(raw)
            return slug, tenant_name, parsed
        except Exception as exc:
            logger.debug("InHire erro ao consultar tenant '%s': %s", slug, exc)
            return slug, slug, []

    def _fetch_job_detail(self, client: httpx.Client, raw_job: RawJob) -> RawJob:
        slug, job_id = raw_job.external_id.split(":", 1)
        try:
            resp = client.get(
                INHIRE_DETAIL_URL.format(job_id=job_id),
                headers={"X-Tenant": slug, "Accept": "application/json"},
                timeout=12.0,
            )
            if resp.status_code == 200:
                detail = resp.json()
                if isinstance(detail, dict):
                    enrich_inhire_job_from_detail(raw_job, detail, tz=self.config.timezone)
        except Exception as exc:
            logger.debug("InHire erro ao buscar detalhe %s: %s", raw_job.external_id, exc)
        return raw_job

    def fetch(
        self,
        window: ScanWindow,
        *,
        existing_ids: set[str] | None = None,
        on_progress: Callable[[str], None] | None = None,
    ) -> list[RawJob]:
        existing = existing_ids or set()
        slugs = self._get_tenant_slugs()
        if not slugs:
            return []

        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(follow_redirects=True)

        candidates: list[RawJob] = []
        total_listed = 0

        try:
            if on_progress:
                on_progress(f"InHire: consultando {len(slugs)} empresas monitoradas...")

            with ThreadPoolExecutor(max_workers=self.config.inhire_max_workers) as pool:
                futures = {pool.submit(self._fetch_tenant_page, client, slug): slug for slug in slugs}
                done_count = 0
                for fut in as_completed(futures):
                    done_count += 1
                    slug, tenant_name, page_jobs = fut.result()
                    total_listed += len(page_jobs)
                    if self._on_tenant_resolved is not None and tenant_name and tenant_name != slug:
                        self._on_tenant_resolved(slug, tenant_name)

                    for raw in page_jobs:
                        # Pré-triagem estrita de nível (estágio/trainee/jr) + área tech antes de chamar detalhes
                        if raw.external_id in existing:
                            candidates.append(raw)
                            continue
                        if classify_level(raw) is not None and is_tech_job(
                            raw, extra_blacklist=self.config.extra_keywords_blacklist
                        ):
                            candidates.append(raw)

                    if on_progress and (done_count % 10 == 0 or done_count == len(slugs)):
                        on_progress(
                            f"InHire: {done_count}/{len(slugs)} empresas varridas "
                            f"({total_listed} vagas abertas, {len(candidates)} candidatas tech)..."
                        )

            # Busca detalhes (data exata lastPublishedAt/publishedAt + descrição) só para novas candidatas tech
            to_enrich = [j for j in candidates if j.external_id not in existing]
            to_enrich = to_enrich[: self.config.inhire_max_detail_fetches]
            if to_enrich:
                if on_progress:
                    on_progress(f"InHire: conferindo data exata e detalhes de {len(to_enrich)} vagas tech...")
                with ThreadPoolExecutor(max_workers=self.config.inhire_max_workers) as pool:
                    detail_futs = [pool.submit(self._fetch_job_detail, client, j) for j in to_enrich]
                    for fut in as_completed(detail_futs):
                        fut.result()
        finally:
            if owns_client:
                client.close()

        return candidates
