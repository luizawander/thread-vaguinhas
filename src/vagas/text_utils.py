from __future__ import annotations

import re
import unicodedata


def normalize_text(text: str) -> str:
    """Remove acentos, colapsa espaços e converte para minúsculas."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", without_accents).strip().lower()


def slugify(text: str, *, max_length: int = 80, fallback: str = "vaga") -> str:
    """Gera slug URL-safe em ASCII a partir de um texto arbitrário."""
    normalized = normalize_text(text)
    slug = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    return slug[:max_length] or fallback
