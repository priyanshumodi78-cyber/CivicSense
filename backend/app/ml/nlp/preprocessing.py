"""Unicode-safe text cleaning, normalization, and keyword extraction for civic complaints.

Designed for English initially and extensible to Devanagari / Indian scripts without
stripping non-ASCII script letters.
"""

from dataclasses import dataclass
import re
import unicodedata

# Matches repeated whitespace after Unicode-aware punctuation/symbol stripping.
_MULTI_SPACE_RE = re.compile(r"\s+")
_MAX_TEXT_LENGTH = 5000


@dataclass(frozen=True)
class CleanedText:
    raw: str
    normalized: str
    tokens: tuple[str, ...]
    word_count: int
    is_empty: bool


def _strip_punctuation_keep_marks(text: str) -> str:
    """Replace punctuation/symbols with spaces while keeping letters, digits, and combining marks.

    Preserves Devanagari and other Indic matras/viramas (Unicode categories Mn/Mc)
    that regex `\\w` mistakenly strips.
    """
    chars: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "N", "M") or ch.isspace():
            chars.append(ch)
        else:
            chars.append(" ")
    return "".join(chars)


def clean_text(text: str | None) -> CleanedText:
    """Normalize complaint text safely, preserving Indian-language Unicode scripts."""
    raw = (text or "")[:_MAX_TEXT_LENGTH]
    normalized = unicodedata.normalize("NFKC", raw).lower()
    normalized = _strip_punctuation_keep_marks(normalized)
    normalized = _MULTI_SPACE_RE.sub(" ", normalized).strip()
    if not normalized:
        return CleanedText(raw=raw, normalized="", tokens=(), word_count=0, is_empty=True)
    tokens = tuple(tok for tok in normalized.split(" ") if tok)
    return CleanedText(
        raw=raw,
        normalized=normalized,
        tokens=tokens,
        word_count=len(tokens),
        is_empty=False,
    )
