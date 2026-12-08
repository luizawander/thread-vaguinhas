from vagas.filters import classify_level, detect_work_mode, extract_tech_tags, is_tech_job
from vagas.models import JobLevel, RawJob, WorkMode


def _make_raw(
    title: str,
    location: str = "São Paulo, SP",
    description: str = "",
    seniority_raw: str = "",
    hint_level: str | None = None,
) -> RawJob:
    return RawJob(
        source="linkedin",
        external_id="123",
        title=title,
        company="TechCorp",
        location=location,
        url="https://www.linkedin.com/jobs/view/123",
        description=description,
        seniority_raw=seniority_raw,
        hint_level=hint_level,
    )


def test_classify_levels_and_reject_senior():
    assert classify_level(_make_raw("Estágio em Desenvolvimento Python")) == JobLevel.ESTAGIO
    assert classify_level(_make_raw("Software Engineering Intern")) == JobLevel.ESTAGIO
    assert classify_level(_make_raw("Programa de Trainee de Tecnologia 2026")) == JobLevel.TRAINEE
    assert classify_level(_make_raw("Desenvolvedor Backend Júnior")) == JobLevel.JUNIOR
    assert classify_level(_make_raw("Analista de Dados Jr")) == JobLevel.JUNIOR

    assert classify_level(_make_raw("Desenvolvedor Backend Sênior")) is None
    assert classify_level(_make_raw("Engenheiro de Software Pleno")) is None
    assert classify_level(_make_raw("Tech Lead Python")) is None


def test_is_tech_job_accepts_tech_and_rejects_non_tech():
    assert is_tech_job(_make_raw("Estágio em Engenharia de Dados")) is True
    assert is_tech_job(_make_raw("Estágio em Arquitetura de Dados")) is True
    assert is_tech_job(_make_raw("AI Engineer Júnior (LLM / MLOps)")) is True
    assert is_tech_job(_make_raw("Analista de MarTech & AI Builder Jr")) is True
    assert is_tech_job(_make_raw("Desenvolvedor Fullstack Júnior")) is True
    assert is_tech_job(_make_raw("Estágio em QA e Automação de Testes")) is True

    institutional_desc = (
        "Somos uma empresa de tecnologia que usa sistemas web, análise de dados e automação "
        "para transformar a educação e o atendimento."
    )
    assert is_tech_job(_make_raw("Estágio em Direito Trabalhista", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("Trainee Comercial e Vendas", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("Analista Financeiro Júnior", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("ANALISTA ADMINISTRATIVO JR", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("ANALISTA ATENDIMENTO JR", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("Analista de Cobrança Júnior", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("Analista de Transportes Jr", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("PROFESSOR - FONOAUDIOLOGIA", description=institutional_desc)) is False
    assert is_tech_job(_make_raw("Estagiário", description=institutional_desc)) is False


def test_work_mode_and_tags():
    raw = _make_raw(
        "Desenvolvedor Fullstack Júnior (Remoto)",
        location="Brasil",
        description="Vaga 100% remota para trabalhar com Python, React, TypeScript e AWS.",
    )
    assert detect_work_mode(raw) == WorkMode.REMOTO
    tags = extract_tech_tags(raw)
    assert "Python" in tags
    assert "React" in tags

    raw_ai = _make_raw("AI Engineer Júnior", description="Atuação com MLOps, LLM e Engenharia de Dados.")
    ai_tags = extract_tech_tags(raw_ai)
    assert "IA/MLOps" in ai_tags
    assert "Eng. de Dados" in ai_tags

    raw_hibrido = _make_raw("Estágio em Dados", location="São Paulo, SP (Híbrido)")
    assert detect_work_mode(raw_hibrido) == WorkMode.HIBRIDO
