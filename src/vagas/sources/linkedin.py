from __future__ import annotations

import logging
import random
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from ..config import AppConfig, LinkedInSearchQuery, TZ
from ..filters import is_pre_filter_candidate
from ..models import PublishedPrecision, RawJob, ScanWindow
from ..schedule_window import ensure_tz
from .base import BaseJobSource

logger = logging.getLogger(__name__)

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.linkedin.com/jobs/search/",
}

JOB_ID_URN_RE = re.compile(r"jobPosting:(\d+)")
JOB_ID_URL_RE = re.compile(r"-(\d+)(?:\?|$|/)")
JOB_VIEW_ID_RE = re.compile(r"/view/(\d+)")

# Parser de datas relativas em inglês e português ("2 hours ago", "há 3 dias", "just now", etc.)
RELATIVE_TIME_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(\d+)\s*(?:second|sec|segundo)s?", re.I), "seconds"),
    (re.compile(r"(\d+)\s*(?:minute|min|minuto)s?", re.I), "minutes"),
    (re.compile(r"(\d+)\s*(?:hour|hr|hora)s?", re.I), "hours"),
    (re.compile(r"(\d+)\s*(?:day|dia)s?", re.I), "days"),
    (re.compile(r"(\d+)\s*(?:week|semana)s?", re.I), "weeks"),
    (re.compile(r"(\d+)\s*(?:month|mes|m[eê]s|meses)", re.I), "months"),
)


def parse_linkedin_time(
    datetime_attr: str | None,
    relative_text: str | None,
    reference_now: datetime,
    tz: ZoneInfo = TZ,
) -> tuple[datetime | None, PublishedPrecision]:
    """Extrai a data/hora de publicação com a melhor precisão disponível."""
    ref = ensure_tz(reference_now, tz)
    rel = (relative_text or "").strip().lower()

    if rel:
        if any(k in rel for k in ("just now", "agora", "momentos")):
            return ref, PublishedPrecision.RELATIVE
        for pattern, unit in RELATIVE_TIME_PATTERNS:
            m = pattern.search(rel)
            if m:
                value = int(m.group(1))
                if unit == "seconds":
                    return ref - timedelta(seconds=value), PublishedPrecision.RELATIVE
                if unit == "minutes":
                    return ref - timedelta(minutes=value), PublishedPrecision.RELATIVE
                if unit == "hours":
                    return ref - timedelta(hours=value), PublishedPrecision.RELATIVE
                if unit == "days":
                    return ref - timedelta(days=value), PublishedPrecision.RELATIVE
                if unit == "weeks":
                    return ref - timedelta(weeks=value), PublishedPrecision.RELATIVE
                if unit == "months":
                    return ref - timedelta(days=value * 30), PublishedPrecision.RELATIVE

    if datetime_attr:
        raw_attr = datetime_attr.strip()
        try:
            if "T" in raw_attr:
                parsed = datetime.fromisoformat(raw_attr.replace("Z", "+00:00"))
                return ensure_tz(parsed, tz), PublishedPrecision.EXACT
            parsed_date = datetime.strptime(raw_attr[:10], "%Y-%m-%d").replace(tzinfo=tz)
            return parsed_date, PublishedPrecision.DATE
        except ValueError:
            pass

    return None, PublishedPrecision.UNKNOWN


def extract_job_id(urn: str | None, href: str | None) -> str | None:
    if urn:
        m = JOB_ID_URN_RE.search(urn)
        if m:
            return m.group(1)
    if href:
        clean_href = href.split("?")[0]
        m = JOB_VIEW_ID_RE.search(clean_href) or JOB_ID_URL_RE.search(clean_href)
        if m:
            return m.group(1)
    return None


def parse_search_results_html(
    html: str,
    reference_now: datetime,
    *,
    hint_level: str | None = None,
    tz: ZoneInfo = TZ,
) -> list[RawJob]:
    """Faz parse do HTML retornado pelo endpoint público `seeMoreJobPostings/search`."""
    soup = BeautifulSoup(html, "lxml")
    cards = soup.select("div.base-card, div.job-search-card")
    if not cards:
        cards = soup.select("li")

    jobs: list[RawJob] = []
    seen_in_page: set[str] = set()

    for card in cards:
        link_el = card.select_one("a.base-card__full-link, a.base-search-card__full-link")
        href = link_el.get("href", "") if link_el else ""
        urn = card.get("data-entity-urn", "")
        if not urn:
            inner = card.select_one("[data-entity-urn]")
            if inner:
                urn = inner.get("data-entity-urn", "")

        job_id = extract_job_id(str(urn), str(href))
        if not job_id or job_id in seen_in_page:
            continue
        seen_in_page.add(job_id)

        title_el = card.select_one("h3.base-search-card__title")
        company_el = card.select_one("h4.base-search-card__subtitle")
        location_el = card.select_one("span.job-search-card__location")
        time_el = card.select_one("time")

        title = title_el.get_text(" ", strip=True) if title_el else ""
        company = company_el.get_text(" ", strip=True) if company_el else "Empresa não informada"
        location = location_el.get_text(" ", strip=True) if location_el else "Brasil"

        if not title:
            continue

        datetime_attr = str(time_el.get("datetime", "")) if time_el else ""
        relative_text = time_el.get_text(" ", strip=True) if time_el else ""
        published_at, precision = parse_linkedin_time(datetime_attr, relative_text, reference_now, tz)

        canonical_url = f"https://www.linkedin.com/jobs/view/{job_id}"
        jobs.append(
            RawJob(
                source="linkedin",
                external_id=job_id,
                title=title,
                company=company,
                location=location,
                url=canonical_url,
                published_at=published_at,
                published_precision=precision,
                published_raw=relative_text or datetime_attr,
                hint_level=hint_level,
            )
        )

    return jobs


def parse_job_detail_html(
    html: str,
    raw_job: RawJob,
    reference_now: datetime,
    tz: ZoneInfo = TZ,
) -> RawJob:
    """Enriquece um RawJob com descrição, senioridade, modalidade e tempo exato."""
    soup = BeautifulSoup(html, "lxml")

    desc_el = soup.select_one("div.show-more-less-html__markup, div.description__text")
    if desc_el:
        raw_job.description = desc_el.get_text(" ", strip=True)

    posted_el = soup.select_one("span.posted-time-ago__text")
    if posted_el:
        posted_text = posted_el.get_text(" ", strip=True)
        parsed_dt, precision = parse_linkedin_time(None, posted_text, reference_now, tz)
        if parsed_dt is not None:
            raw_job.published_at = parsed_dt
            raw_job.published_precision = precision
            raw_job.published_raw = posted_text

    # Critérios da vaga (Nível de experiência, Tipo de emprego, etc.)
    for item in soup.select("li.description__job-criteria-item"):
        header_el = item.select_one("h3.description__job-criteria-subheader")
        val_el = item.select_one("span.description__job-criteria-text")
        if not header_el or not val_el:
            continue
        header_txt = header_el.get_text(" ", strip=True).lower()
        val_txt = val_el.get_text(" ", strip=True)
        if any(k in header_txt for k in ("seniority", "experiência", "experiencia", "nível", "nivel")):
            raw_job.seniority_raw = val_txt

    # Link de candidatura externa (quando presente)
    apply_code = soup.select_one("code#applyUrl")
    if apply_code:
        raw_code = apply_code.get_text(strip=True).strip('"')
        if raw_code.startswith("http"):
            raw_job.apply_url = raw_code

    return raw_job


class LinkedInJobSource(BaseJobSource):
    name = "linkedin"
    display_name = "LinkedIn"
    description = "Busca pública anônima · Brasil (Estágio, Trainee e Júnior)"
    badge_text = "in"
    accent_color = "#0a66c2"

    def __init__(
        self,
        config: AppConfig | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config or AppConfig()
        self._external_client = client

    def _request_with_retry(
        self,
        client: httpx.Client,
        url: str,
        params: dict[str, str | int] | None = None,
        retries: int = 3,
    ) -> str | None:
        for attempt in range(retries):
            try:
                resp = client.get(url, params=params, timeout=20.0)
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 429:
                    wait = (attempt + 1) * 3.0 + random.uniform(0.3, 1.2)
                    logger.warning("LinkedIn rate limit (429). Aguardando %.1fs...", wait)
                    time.sleep(wait)
                    continue
                if resp.status_code in (400, 404):
                    return None
                logger.warning("LinkedIn HTTP %s em %s", resp.status_code, url)
                time.sleep(1.5)
            except httpx.HTTPError as exc:
                logger.warning("Erro HTTP ao consultar LinkedIn: %s", exc)
                time.sleep(1.5)
        return None

    def _build_tpr_param(self, window: ScanWindow) -> str:
        seconds = window.duration_seconds + self.config.window_safety_margin_sec
        # LinkedIn aceita r<segundos>; garantimos mínimo de 3600s (1h)
        seconds = max(3600, seconds)
        return f"r{seconds}"

    def _fetch_query(
        self,
        client: httpx.Client,
        query: LinkedInSearchQuery,
        tpr_param: str,
        window: ScanWindow,
    ) -> list[RawJob]:
        collected: list[RawJob] = []
        for page in range(self.config.linkedin_pages_per_query):
            params: dict[str, str | int] = {
                "keywords": query.keywords,
                "location": self.config.linkedin_location,
                "geoId": self.config.linkedin_geo_id,
                "f_TPR": tpr_param,
                "f_E": ",".join(query.experience_levels),
                "sortBy": "DD",
                "start": page * 10,
            }
            html = self._request_with_retry(client, SEARCH_URL, params=params)
            if not html:
                break
            page_jobs = parse_search_results_html(
                html,
                reference_now=window.end,
                hint_level=query.hint_level,
                tz=self.config.timezone,
            )
            if not page_jobs:
                break
            collected.extend(page_jobs)
            if len(page_jobs) < 8:
                break
            time.sleep(self.config.linkedin_request_delay_sec)
        return collected

    def fetch(
        self,
        window: ScanWindow,
        *,
        existing_ids: set[str] | None = None,
        on_progress: Callable[[str], None] | None = None,
    ) -> list[RawJob]:
        existing = existing_ids or set()
        tpr_param = self._build_tpr_param(window)
        unique_jobs: dict[str, RawJob] = {}

        owns_client = self._external_client is None
        client = self._external_client or httpx.Client(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
        )

        try:
            total_queries = len(self.config.linkedin_queries)
            for idx, query in enumerate(self.config.linkedin_queries, start=1):
                if on_progress:
                    on_progress(
                        f"LinkedIn [{idx}/{total_queries}]: buscando '{query.keywords}' ({tpr_param})..."
                    )
                batch = self._fetch_query(client, query, tpr_param, window)
                for job in batch:
                    if job.external_id not in unique_jobs:
                        unique_jobs[job.external_id] = job
                time.sleep(self.config.linkedin_request_delay_sec)

            # Enriquecimento de detalhes apenas para vagas novas e promissoras
            if self.config.linkedin_fetch_details:
                candidates = [
                    j
                    for j in unique_jobs.values()
                    if j.external_id not in existing
                    and is_pre_filter_candidate(j, self.config.extra_keywords_blacklist)
                ]
                candidates = candidates[: self.config.linkedin_max_detail_fetches]
                for idx, raw_job in enumerate(candidates, start=1):
                    if on_progress and (idx == 1 or idx % 10 == 0 or idx == len(candidates)):
                        on_progress(f"LinkedIn: enriquecendo detalhes ({idx}/{len(candidates)})...")
                    detail_html = self._request_with_retry(
                        client,
                        DETAIL_URL.format(job_id=raw_job.external_id),
                        retries=2,
                    )
                    if detail_html:
                        parse_job_detail_html(
                            detail_html,
                            raw_job,
                            reference_now=window.end,
                            tz=self.config.timezone,
                        )
                    time.sleep(self.config.linkedin_request_delay_sec + random.uniform(0.2, 0.7))
        finally:
            if owns_client:
                client.close()

        return list(unique_jobs.values())
