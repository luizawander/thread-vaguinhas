from __future__ import annotations

import re

from .models import JobLevel, RawJob, WorkMode
from .text_utils import normalize_text


# Termos de senioridade que desqualificam a vaga se aparecerem no título
SENIORITY_BLOCKLIST_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"\bsenior\b",
        r"\bsr\.?\b",
        r"\bpleno\b",
        r"\bpl\.?\b",
        r"\bstaff\b",
        r"\bprincipal\b",
        r"\btech\s*lead\b",
        r"\bteam\s*lead\b",
        r"\blead\b",
        r"\blider\b",
        r"\bcoordenador(?:a)?\b",
        r"\bgerente\b",
        r"\bmanager\b",
        r"\bdiretor(?:a)?\b",
        r"\bhead\s+of\b",
        r"\bespecialista\b",
        r"\bspecialist\b",
        r"\bmaster\b",
        r"\bsupervisor(?:a)?\b",
        r"\bmid[\s-]?level\b",
        r"\biii\b",
        r"\bii\b",
    )
)

# Áreas claramente não-tech (se aparecerem no título e não houver sinal tech forte)
NON_TECH_TITLE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"\badministrativ[oa]\b",
        r"\batendimento\b",
        r"\bcobranca\b",
        r"\btransportes?\b",
        r"\bfrota\b",
        r"\bexperiencia\s+do\s+cliente\b",
        r"\bsucesso\s+do\s+cliente\b",
        r"\brelacionamento\s+com\s+o\s+cliente\b",
        r"\boperacoes\s+com\s+o\s+cliente\b",
        r"\bcustomer\s+(?:success|experience|service)\b",
        r"\bsac\b",
        r"\bcall\s*center\b",
        r"\btelemarketing\b",
        r"\bbackoffice\b",
        r"\bprofessor(?:a)?\b",
        r"\bdocente\b",
        r"\bfonoaudiologia\b",
        r"\bdireito\b",
        r"\bjuridic[oa]\b",
        r"\badvogad[oa]\b",
        r"\bcontabil(?:idade)?\b",
        r"\bfiscal\b",
        r"\btributari[oa]\b",
        r"\bauditoria\b",
        r"\bcontroladoria\b",
        r"\bfaturamento\b",
        r"\bfolha\s+de\s+pagamento\b",
        r"\bcredito\b",
        r"\benfermagem\b",
        r"\bmedicin[a]\b",
        r"\bfarmaci[a]\b",
        r"\bnutricao\b",
        r"\bpsicologi[a]\b",
        r"\bfisioterapi[a]\b",
        r"\bodontologi[a]\b",
        r"\bpedagogi[a]\b",
        r"\bveterinari[a]\b",
        r"\bbiologi[a]\b",
        r"\brecursos\s+humanos\b",
        r"\brh\b",
        r"\bdepartamento\s+pessoal\b",
        r"\bfinanceir[oa]\b",
        r"\btesouraria\b",
        r"\bcomercial\b",
        r"\bvendas\b",
        r"\bpre[\s-]?vendas\b",
        r"\bsdr\b",
        r"\bbdr\b",
        r"\bcloser\b",
        r"\bvarejo\b",
        r"\blogistica\b",
        r"\balmoxarifado\b",
        r"\bsupply\s+chain\b",
        r"\bcompras\b",
        r"\bmarketing\b",
        r"\bsocial\s+media\b",
        r"\bcomunicacao\b",
        r"\bjornalismo\b",
        r"\brelacoes\s+publicas\b",
        r"\brecepcao\b",
        r"\bsecretariad[oa]\b",
        r"\bengenhari[oa](?:\(a\))?\s+civil\b",
        r"\bengenheir[oa](?:\(a\))?\s+civil\b",
        r"\bengenharia\s+civil\b",
        r"\bengenheir[oa](?:\(a\))?\s+mecanic[oa]\b",
        r"\bengenharia\s+mecanica\b",
        r"\bengenharia\s+quimica\b",
        r"\bengenharia\s+ambiental\b",
        r"\bengenharia\s+agronomica\b",
        r"\barquitetura\s+e\s+urbanismo\b",
    )
)

# Sinais fortes de tecnologia no título
TECH_TITLE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"\bdesenvolvedor(?:a)?\b",
        r"\bdesenvolvimento\b",
        r"\bdeveloper\b",
        r"\bdev\b",
        r"\bprogramador(?:a)?\b",
        r"\bprogramacao\b",
        r"\bsoftware\b",
        r"\bfront[\s-]?end\b",
        r"\bback[\s-]?end\b",
        r"\bfull[\s-]?stack\b",
        r"\bmobile\b",
        r"\bandroid\b",
        r"\bios\b",
        r"\bflutter\b",
        r"\breact\b",
        r"\bangular\b",
        r"\bvue\b",
        r"\bnode\.?js\b",
        r"\bpython\b",
        r"\bjava\b",
        r"\bspring\b",
        r"\bjavascript\b",
        r"\btypescript\b",
        r"\bkotlin\b",
        r"\bswift\b",
        r"\bc#\b",
        r"\bcsharp\b",
        r"\.net\b",
        r"\bdotnet\b",
        r"\bgolang\b",
        r"\brust\b",
        r"\bphp\b",
        r"\blaravel\b",
        r"\bruby\b",
        r"\bdados\b",
        r"\bdata\b",
        r"\banalytics\b",
        r"\bbusiness\s+intelligence\b",
        r"\bpower\s*bi\b",
        r"\bciencia\s+de\s+dados\b",
        r"\bengenharia\s+de\s+dados\b",
        r"\barquitetura\s+de\s+dados\b",
        r"\bbi\b",
        r"\bsql\b",
        r"\bmachine\s+learning\b",
        r"\bdeep\s+learning\b",
        r"\bmlops\b",
        r"\bllm\b",
        r"\bgenai\b",
        r"\bgenerative\s+ai\b",
        r"\bnlp\b",
        r"\bvisao\s+computacional\b",
        r"\bcomputer\s+vision\b",
        r"\bai\s+engineer(?:ing)?\b",
        r"\bia\s+engineer(?:ing)?\b",
        r"\bai\s+builder\b",
        r"\binteligencia\s+artificial\b",
        r"\banalise\s+e\s+desenvolvimento\b",
        r"\bapplication\s+support\b",
        r"\bsolutions\s+architect\b",
        r"\btecnico\s+(?:de|em)\s+(?:ti|informatica)\b",
        r"\bqa\b",
        r"\bquality\s+assurance\b",
        r"\bqualidade\s+de\s+software\b",
        r"\btester\b",
        r"\btestes\b",
        r"\bdevops\b",
        r"\bsre\b",
        r"\bcloud\b",
        r"\baws\b",
        r"\bazure\b",
        r"\bgcp\b",
        r"\binfraestrutura\b",
        r"\bredes\b",
        r"\bsuporte\s+(?:de\s+)?ti\b",
        r"\bsuporte\s+tecnico\b",
        r"\bhelp\s*desk\b",
        r"\bservice\s*desk\b",
        r"\bseguranca\s+da\s+informacao\b",
        r"\bcyber\s*security\b",
        r"\bciberseguranca\b",
        r"\binfosec\b",
        r"\bappsec\b",
        r"\btecnologia\s+da\s+informacao\b",
        r"\btecnologia\b",
        r"\btech\b",
        r"\bti\b",
        r"\bsistemas\b",
        r"\bux\b",
        r"\bui\b",
        r"\bproduct\s+design(?:er)?\b",
        r"\bproduct\s+(?:manager|owner)\b",
        r"\bproduto(?:s)?\s+(?:digitai?s?|tech)\b",
        r"\bsap\b",
        r"\babap\b",
        r"\bsalesforce\b",
        r"\bservicenow\b",
        r"\bdba\b",
        r"\bbanco\s+de\s+dados\b",
        r"\bembarcados\b",
        r"\bembedded\b",
        r"\bfirmware\b",
        r"\bweb\b",
        r"\bsite\s+reliability\b",
        r"\bautomacao\b",
        r"\brpa\b",
        r"\bcomputacao\b",
        r"\binformatica\b",
    )
)

ESTAGIO_PATTERNS = (
    re.compile(r"\bestagi[oa](?:ri[oa])?\b"),
    re.compile(r"\bintern(?:ship)?\b"),
    re.compile(r"\bbolsista\b"),
)

TRAINEE_PATTERNS = (
    re.compile(r"\btrainee\b"),
    re.compile(r"\bjovem\s+talento\b"),
)

JUNIOR_PATTERNS = (
    re.compile(r"\bjunior\b"),
    re.compile(r"\bjr\.?\b"),
    re.compile(r"\bentry[\s-]?level\b"),
    re.compile(r"\bnivel\s*(?:1|i)\b"),
    re.compile(r"\b(?:desenvolvedor|developer|engenheiro|analista|qa|tester)\s+i\b"),
    re.compile(r"\bassistente\s+(?:de\s+)?(?:ti|tecnologia|dados|sistemas|suporte)\b"),
    re.compile(r"\bauxiliar\s+(?:de\s+)?(?:ti|tecnologia|suporte)\b"),
)

TECH_TAG_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Python", re.compile(r"\bpython\b")),
    ("Java/Spring", re.compile(r"\bjava\b(?!script)|\bspring\b")),
    ("JavaScript", re.compile(r"\bjavascript\b|\bjs\b")),
    ("TypeScript", re.compile(r"\btypescript\b|\bts\b")),
    ("React", re.compile(r"\breact(?:\.js|\s+native)?\b")),
    ("Vue/Angular", re.compile(r"\bvue(?:\.js)?\b|\bangular\b")),
    ("Node.js", re.compile(r"\bnode(?:\.js|js)?\b")),
    ("C#/.NET", re.compile(r"\bc#\b|\bcsharp\b|\b\.net\b|\bdotnet\b")),
    ("PHP/Laravel", re.compile(r"\bphp\b|\blaravel\b")),
    ("Ruby", re.compile(r"\bruby\b|\brails\b")),
    ("Go", re.compile(r"\bgolang\b")),
    ("Mobile", re.compile(r"\bandroid\b|\bios\b|\bflutter\b|\breact\s+native\b|\bkotlin\b|\bswift\b|\bmobile\b")),
    ("Frontend", re.compile(r"\bfront[\s-]?end\b")),
    ("Backend", re.compile(r"\bback[\s-]?end\b")),
    ("Fullstack", re.compile(r"\bfull[\s-]?stack\b")),
    ("Eng. de Dados", re.compile(r"\bengenharia\s+de\s+dados\b|\bdata\s+engineer(?:ing)?\b|\barquitetura\s+de\s+dados\b|\betl\b|\bspark\b|\bairflow\b|\bdatabricks\b")),
    ("Dados/BI", re.compile(r"\bdados\b|\bdata\b|\bpower\s*bi\b|\bbusiness\s+intelligence\b|\bciencia\s+de\s+dados\b|\banalytics\b|\bsql\b")),
    ("IA/MLOps", re.compile(r"\bmachine\s+learning\b|\bdeep\s+learning\b|\bmlops\b|\binteligencia\s+artificial\b|\bllm\b|\bgenai\b|\bnlp\b|\bai\s+engineer(?:ing)?\b|\bvisao\s+computacional\b")),
    ("QA", re.compile(r"\bqa\b|\bqualidade\s+de\s+software\b|\btester\b|\btestes\b")),
    ("Cloud/DevOps", re.compile(r"\bdevops\b|\bcloud\b|\baws\b|\bazure\b|\bgcp\b|\bsre\b|\bkubernetes\b|\bdocker\b")),
    ("Segurança", re.compile(r"\bseguranca\s+da\s+informacao\b|\bcyber\s*security\b|\bciberseguranca\b|\binfosec\b|\bappsec\b")),
    ("Suporte/Infra", re.compile(r"\bsuporte\b|\binfraestrutura\b|\bhelp\s*desk\b|\bservice\s*desk\b|\bredes\b")),
    ("UX/UI", re.compile(r"\bux\b|\bui\b|\bproduct\s+design\b")),
    ("Produto", re.compile(r"\bproduct\s+(?:manager|owner)\b|\bproduto(?:s)?\s+(?:digitai?s?|tech)\b")),
    ("RPA/Automação", re.compile(r"\brpa\b|\bautomacao\b")),
    ("SAP/Salesforce", re.compile(r"\bsap\b|\babap\b|\bsalesforce\b|\bservicenow\b")),
)


def classify_level(raw: RawJob) -> JobLevel | None:
    """Classifica o nível da vaga (estagio / trainee / junior) ou retorna None se não for elegível."""
    title_norm = normalize_text(raw.title)
    seniority_norm = normalize_text(raw.seniority_raw)

    # 1. Estágio e Trainee no título têm prioridade alta
    if any(p.search(title_norm) for p in ESTAGIO_PATTERNS):
        return JobLevel.ESTAGIO
    if any(p.search(title_norm) for p in TRAINEE_PATTERNS):
        return JobLevel.TRAINEE

    # 2. Rejeita senioridades altas no título (Sênior, Pleno, Lead, Gerente, etc.)
    if any(p.search(title_norm) for p in SENIORITY_BLOCKLIST_PATTERNS):
        return None

    # 3. Júnior explícito no título
    if any(p.search(title_norm) for p in JUNIOR_PATTERNS):
        return JobLevel.JUNIOR

    # 4. Fallback pela senioridade oficial da plataforma (quando confiável)
    if any(k in seniority_norm for k in ("internship", "estagio", "estagiario")):
        return JobLevel.ESTAGIO

    if any(k in seniority_norm for k in ("entry level", "assistente")):
        # Aceita como Júnior apenas se a senioridade oficial é Entry level e não há sinal de pleno/senior
        if raw.hint_level == "trainee":
            return JobLevel.TRAINEE
        if raw.hint_level in ("junior", "estagio"):
            return JobLevel.JUNIOR

    return None


# Fallback de descrição só para títulos puramente genéricos de programa (ex: "Programa de Trainee 2026")
GENERIC_PROGRAM_TITLE_RE = re.compile(
    r"^(?:programa\s+de\s+)?(?:trainee|estagi[oa](?:ri[oa])?)(?:\s+(?:202\d|corporativo|nacional|brasil))?$"
)

# Termos estritamente técnicos (evitam falsos positivos em textos institucionais como "empresa de tecnologia")
STRICT_TECH_DESC_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p)
    for p in (
        r"\bpython\b",
        r"\bjava\b(?!script)",
        r"\bjavascript\b",
        r"\btypescript\b",
        r"\breact\b",
        r"\bnode\.?js\b",
        r"\bc#\b|\b\.net\b|\bdotnet\b",
        r"\bgolang\b|\bphp\b|\blaravel\b|\bflutter\b|\bkotlin\b|\bswift\b",
        r"\bsql\b",
        r"\bgit\b|\bgithub\b",
        r"\bapi\s*rest\b|\brest\s*api\b|\bgraphql\b",
        r"\bdocker\b|\bkubernetes\b|\bterraform\b",
        r"\baws\b|\bazure\b|\bgcp\b|\bdevops\b|\bmlops\b",
        r"\bmachine\s+learning\b|\bdeep\s+learning\b|\bllm\b",
        r"\bdesenvolvimento\s+de\s+software\b|\bengenharia\s+de\s+software\b",
        r"\bbanco\s+de\s+dados\b|\bpower\s*bi\b|\bairflow\b|\bspark\b",
        r"\bautomacao\s+de\s+testes\b|\bquality\s+assurance\b",
    )
)


def is_tech_job(raw: RawJob, extra_blacklist: tuple[str, ...] = ()) -> bool:
    """Verifica se a vaga pertence à área de tecnologia (exigindo sinal tech no título)."""
    title_norm = normalize_text(raw.title)
    desc_norm = normalize_text(raw.description[:2000])

    for blocked in extra_blacklist:
        b = normalize_text(blocked)
        if b and b in title_norm:
            return False

    has_tech_in_title = any(p.search(title_norm) for p in TECH_TITLE_PATTERNS)
    if has_tech_in_title:
        return True

    # Se o título menciona área explicitamente não-tech (administrativo, atendimento, cobrança, etc.), descarta
    if any(p.search(title_norm) for p in NON_TECH_TITLE_PATTERNS):
        return False

    # Fallback restrito: apenas títulos genéricos ("Programa de Trainee 2026") com múltiplos termos técnicos reais
    if desc_norm and GENERIC_PROGRAM_TITLE_RE.match(title_norm):
        matches = sum(1 for p in STRICT_TECH_DESC_PATTERNS if p.search(desc_norm))
        if matches >= 3:
            return True

    return False


def detect_work_mode(raw: RawJob) -> WorkMode:
    """Detecta modalidade: remoto, hibrido, presencial ou nao_informado."""
    combined = normalize_text(
        " ".join([raw.work_mode_hint, raw.location, raw.title, raw.description[:1200]])
    )

    # Prioriza o que aparece em hint/localização/título antes da descrição longa
    header = normalize_text(" ".join([raw.work_mode_hint, raw.location, raw.title]))
    for text in (header, combined):
        if re.search(r"\bhibrid[oa]\b|\bhybrid\b|\bsemi[\s-]?presencial\b", text):
            return WorkMode.HIBRIDO
        if re.search(
            r"\bremoto\b|\bremote\b|\bhome[\s-]?office\b|\bteletrabalho\b|\b100%\s*remoto\b",
            text,
        ):
            return WorkMode.REMOTO
        if re.search(r"\bpresencial\b|\bon[\s-]?site\b|\bonsite\b", text):
            return WorkMode.PRESENCIAL

    return WorkMode.NAO_INFORMADO


def extract_tech_tags(raw: RawJob, max_tags: int = 4) -> list[str]:
    text = normalize_text(f"{raw.title} {raw.description[:1500]}")
    tags: list[str] = []
    for label, pattern in TECH_TAG_RULES:
        if pattern.search(text):
            tags.append(label)
            if len(tags) >= max_tags:
                break
    return tags


def is_pre_filter_candidate(raw: RawJob, extra_blacklist: tuple[str, ...] = ()) -> bool:
    """Pré-filtro rápido usando apenas os dados do card (antes de buscar detalhes da vaga)."""
    title_norm = normalize_text(raw.title)
    if not title_norm:
        return False

    for blocked in extra_blacklist:
        b = normalize_text(blocked)
        if b and b in title_norm:
            return False

    is_estagio_or_trainee = any(p.search(title_norm) for p in ESTAGIO_PATTERNS) or any(
        p.search(title_norm) for p in TRAINEE_PATTERNS
    )
    if not is_estagio_or_trainee and any(p.search(title_norm) for p in SENIORITY_BLOCKLIST_PATTERNS):
        return False

    has_tech = any(p.search(title_norm) for p in TECH_TITLE_PATTERNS)
    if not has_tech and any(p.search(title_norm) for p in NON_TECH_TITLE_PATTERNS):
        return False

    return True
