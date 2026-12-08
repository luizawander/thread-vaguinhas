from datetime import datetime

from vagas.config import TZ
from vagas.models import PublishedPrecision
from vagas.sources.linkedin import (
    parse_job_detail_html,
    parse_linkedin_time,
    parse_search_results_html,
)

SAMPLE_SEARCH_HTML = """
<li>
  <div class="base-card job-search-card" data-entity-urn="urn:li:jobPosting:4123456789">
    <a class="base-card__full-link" href="https://br.linkedin.com/jobs/view/estagio-desenvolvimento-python-4123456789?trackingId=abc"></a>
    <h3 class="base-search-card__title">Estágio em Desenvolvimento Python</h3>
    <h4 class="base-search-card__subtitle">Nubank</h4>
    <span class="job-search-card__location">São Paulo, SP</span>
    <time datetime="2026-12-06">há 4 horas</time>
  </div>
</li>
"""

SAMPLE_DETAIL_HTML = """
<div class="top-card-layout">
  <span class="posted-time-ago__text">3 hours ago</span>
</div>
<div class="show-more-less-html__markup">
  Vaga híbrida em São Paulo para atuar com Python, SQL e AWS.
</div>
<ul>
  <li class="description__job-criteria-item">
    <h3 class="description__job-criteria-subheader">Nível de experiência</h3>
    <span class="description__job-criteria-text">Estágio</span>
  </li>
</ul>
"""


def test_parse_search_results_and_details():
    now = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
    jobs = parse_search_results_html(SAMPLE_SEARCH_HTML, reference_now=now, hint_level="estagio")
    assert len(jobs) == 1
    job = jobs[0]
    assert job.external_id == "4123456789"
    assert job.title == "Estágio em Desenvolvimento Python"
    assert job.company == "Nubank"
    assert job.url == "https://www.linkedin.com/jobs/view/4123456789"
    assert job.published_precision == PublishedPrecision.RELATIVE
    assert job.published_at == datetime(2026, 12, 7, 6, 0, tzinfo=TZ)

    enriched = parse_job_detail_html(SAMPLE_DETAIL_HTML, job, reference_now=now)
    assert "Python" in enriched.description
    assert enriched.seniority_raw == "Estágio"
    assert enriched.published_at == datetime(2026, 12, 7, 7, 0, tzinfo=TZ)


def test_parse_linkedin_time_variants():
    now = datetime(2026, 12, 7, 12, 0, tzinfo=TZ)
    dt, prec = parse_linkedin_time(None, "2 days ago", now)
    assert prec == PublishedPrecision.RELATIVE
    assert dt == datetime(2026, 12, 5, 12, 0, tzinfo=TZ)

    dt2, prec2 = parse_linkedin_time("2026-12-06", "", now)
    assert prec2 == PublishedPrecision.DATE
    assert dt2.date() == datetime(2026, 12, 6, tzinfo=TZ).date()
