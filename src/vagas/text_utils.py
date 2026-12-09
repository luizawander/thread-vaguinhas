from __future__ import annotations

import hashlib
import re
import unicodedata

_CORP_SUFFIX_RE = re.compile(r"\b(ltda|me|epp|eireli|s/?a|inc|corp|brasil|brazil)\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_text(text: str) -> str:
    """Remove acentos, colapsa espaços e converte para minúsculas."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def slugify(text: str, *, max_length: int = 80, fallback: str = "vaga") -> str:
    """Gera slug URL-safe em ASCII a partir de um texto arbitrário."""
    normalized = normalize_text(text)
    slug = _NON_ALNUM_RE.sub("-", normalized).strip("-")
    return slug[:max_length] or fallback


def compute_job_fingerprint(company: str, title: str) -> str:
    """Gera uma assinatura determinística (16 hex) para deduplicação cross-source.

    Normaliza empresa e título removendo acentos, pontuação e sufixos societários
    para detectar quando a mesma vaga é republicada em fontes diferentes
    (ex.: Indeed e InHire).
    """
    comp_norm = _CORP_SUFFIX_RE.sub(" ", normalize_text(company))
    comp_clean = _NON_ALNUM_RE.sub(" ", comp_norm).strip()
    title_clean = _NON_ALNUM_RE.sub(" ", normalize_text(title)).strip()
    canonical = f"{comp_clean}|{title_clean}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
