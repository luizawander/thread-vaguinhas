from __future__ import annotations

import re

from .models import JobLevel, WorkMode
from .text_utils import normalize_text

TWEET_MAX_LEN = 280
TWITTER_URL_LEN = 23
URL_RE = re.compile(r"https?://\S+")

WORK_MODE_DISPLAY = {
    WorkMode.REMOTO: "Remoto",
    WorkMode.HIBRIDO: "Híbrido",
    WorkMode.PRESENCIAL: "Presencial",
    WorkMode.NAO_INFORMADO: "",
}

BRAZIL_UFS: tuple[str, ...] = (
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
    "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
    "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
)

STATE_NAME_TO_UF: tuple[tuple[str, str], ...] = (
    ("acre", "AC"),
    ("alagoas", "AL"),
    ("amapa", "AP"),
    ("amazonas", "AM"),
    ("bahia", "BA"),
    ("ceara", "CE"),
    ("distrito federal", "DF"),
    ("espirito santo", "ES"),
    ("goias", "GO"),
    ("maranhao", "MA"),
    ("mato grosso do sul", "MS"),
    ("mato grosso", "MT"),
    ("minas gerais", "MG"),
    ("paraiba", "PB"),
    ("parana", "PR"),
    ("pernambuco", "PE"),
    ("piaui", "PI"),
    ("rio de janeiro", "RJ"),
    ("rio grande do norte", "RN"),
    ("rio grande do sul", "RS"),
    ("rondonia", "RO"),
    ("roraima", "RR"),
    ("santa catarina", "SC"),
    ("sao paulo", "SP"),
    ("sergipe", "SE"),
    ("tocantins", "TO"),
    ("para", "PA"),
)

CITY_TO_UF: tuple[tuple[str, str], ...] = (
    ("belo horizonte", "MG"),
    ("uberlandia", "MG"),
    ("contagem", "MG"),
    ("juiz de fora", "MG"),
    ("curitiba", "PR"),
    ("maringa", "PR"),
    ("londrina", "PR"),
    ("porto alegre", "RS"),
    ("caxias do sul", "RS"),
    ("guaiba", "RS"),
    ("cachoeirinha", "RS"),
    ("florianopolis", "SC"),
    ("joinville", "SC"),
    ("blumenau", "SC"),
    ("campinas", "SP"),
    ("barueri", "SP"),
    ("osasco", "SP"),
    ("guarulhos", "SP"),
    ("santos", "SP"),
    ("sorocaba", "SP"),
    ("ribeirao preto", "SP"),
    ("sao jose dos campos", "SP"),
    ("indaiatuba", "SP"),
    ("valinhos", "SP"),
    ("cotia", "SP"),
    ("jundiai", "SP"),
    ("santo andre", "SP"),
    ("sao bernardo", "SP"),
    ("sao caetano", "SP"),
    ("niteroi", "RJ"),
    ("brasilia", "DF"),
    ("salvador", "BA"),
    ("recife", "PE"),
    ("fortaleza", "CE"),
    ("goiania", "GO"),
    ("vitoria", "ES"),
    ("manaus", "AM"),
    ("belem", "PA"),
    ("natal", "RN"),
    ("joao pessoa", "PB"),
    ("maceio", "AL"),
    ("aracaju", "SE"),
    ("sao luis", "MA"),
    ("teresina", "PI"),
    ("cuiaba", "MT"),
    ("campo grande", "MS"),
)

# Casa siglas de UF precedidas por separadores comuns (ex: "São Paulo, SP", "Maringá/PR", "SP, Brazil", "(MG)")
UF_TOKEN_RE = re.compile(
    r"(?:^|[\s,/\-\(\|])(" + "|".join(BRAZIL_UFS) + r")(?:$|[\s,/\-\)\|])"
)
# Abreviação informal comum em títulos no Brasil ("BH" -> MG)
BH_RE = re.compile(r"(?:^|[\s,/\-\(\|])BH(?:$|[\s,/\-\)\|])")


def extract_brazil_state(location: str, title: str = "") -> str:
    """Extrai a sigla do estado brasileiro (UF, ex.: 'SP', 'MG') a partir de location ou title."""
    for raw_text in (location, title):
        if not raw_text:
            continue

        # 1. Sigla UF maiúscula explícita (evita falsos positivos com palavras em minúsculo como 'de', 'pa', 'se')
        m = UF_TOKEN_RE.search(raw_text)
        if m:
            return m.group(1)

        if BH_RE.search(raw_text):
            return "MG"

        # 2. Nome do estado por extenso
        norm = normalize_text(raw_text)
        for state_name, uf in STATE_NAME_TO_UF:
            if re.search(rf"\b{re.escape(state_name)}\b", norm):
                return uf

        # 3. Principais capitais e cidades metropolitanas (ex.: "Belo Horizonte e Região")
        for city_name, uf in CITY_TO_UF:
            if re.search(rf"\b{re.escape(city_name)}\b", norm):
                return uf

    return ""


def twitter_char_length(text: str) -> int:
    """Calcula o comprimento do tweet conforme regra do X/Twitter (URLs = 23 chars)."""
    total = 0
    last_idx = 0
    for match in URL_RE.finditer(text):
        total += match.start() - last_idx
        total += TWITTER_URL_LEN
        last_idx = match.end()
    total += len(text) - last_idx
    return total


def format_tweet(
    *,
    title: str,
    company: str,
    location: str,
    level: JobLevel,
    work_mode: WorkMode,
    url: str,
    tech_tags: list[str] | None = None,
    hashtags: tuple[str, ...] = (),
) -> str:
    """Formata uma vaga no padrão limpo de thread para o X/Twitter:

    Empresa
    Titulo da vaga - Modalidade - Estado
    link

    Regras:
    - Sem emojis e sem hashtags.
    - Sem cidade (apenas a UF do estado).
    - Se a vaga for Remota, não menciona o estado.
    """
    del level, tech_tags, hashtags  # mantidos na assinatura por compatibilidade

    clean_company = re.sub(r"\s+", " ", company or "").strip().strip('"')
    clean_title = re.sub(r"\s+", " ", title or "").strip().strip('"')
    mode_label = WORK_MODE_DISPLAY[work_mode]

    # Se for Remoto, não inclui o estado
    state_uf = "" if work_mode == WorkMode.REMOTO else extract_brazil_state(location, clean_title)

    parts = [clean_title]
    if mode_label:
        parts.append(mode_label)
    if state_uf:
        parts.append(state_uf)

    info_line = " - ".join(parts)
    candidate = f"{clean_company}\n{info_line}\n{url}"

    if twitter_char_length(candidate) <= TWEET_MAX_LEN:
        return candidate

    # Se um título muito longo passar de 280 chars, encurta apenas o título mantendo empresa, modalidade, estado e link
    excess = twitter_char_length(candidate) - TWEET_MAX_LEN
    max_title = max(20, len(clean_title) - excess - 3)
    short_title = clean_title[:max_title].rstrip(" -|/,") + "..."
    short_parts = [short_title]
    if mode_label:
        short_parts.append(mode_label)
    if state_uf:
        short_parts.append(state_uf)
    return f"{clean_company}\n{' - '.join(short_parts)}\n{url}"


def pack_thread_tweets(
    blocks: list[str],
    max_len: int = TWEET_MAX_LEN,
    max_jobs_per_tweet: int = 3,
) -> list[str]:
    """Agrupa blocos individuais de vagas em tweets de uma thread respeitando 280 chars e até 3 vagas/tweet."""
    tweets: list[str] = []
    current_blocks: list[str] = []

    for raw_block in blocks:
        block = raw_block.strip()
        if not block:
            continue

        if not current_blocks:
            current_blocks.append(block)
            continue

        candidate = "\n\n".join([*current_blocks, block])
        if len(current_blocks) < max_jobs_per_tweet and twitter_char_length(candidate) <= max_len:
            current_blocks.append(block)
        else:
            tweets.append("\n\n".join(current_blocks))
            current_blocks = [block]

    if current_blocks:
        tweets.append("\n\n".join(current_blocks))

    return tweets
