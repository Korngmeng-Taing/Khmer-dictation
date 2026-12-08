"""Khmer Unicode normalization, validation, and linguistic feature helpers."""

import re
import unicodedata

# Khmer Unicode block (U+1780..U+17FF) and Khmer Symbols (U+19E0..U+19FF)
KHMER_CHAR_RE = re.compile(r"[\u1780-\u17FF\u19E0-\u19FF]")
KHMER_CONSONANT_RE = re.compile(r"[\u1780-\u17A2]")
KHMER_DEPENDENT_VOWEL_RE = re.compile(r"[\u17B6-\u17C5]")
KHMER_SIGN_RE = re.compile(r"[\u17C6-\u17D3\u17DD]")
KHMER_COENG = "\u17D2"
KHMER_KHAN = "\u17D4"
KHMER_BARIYOOSAN = "\u17D5"
KHMER_CAMNUC_PII_KUUH = "\u17D6"
KHMER_LEK_TOO = "\u17D7"

# Non-printable control characters (excluding normal whitespace handled separately)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\uFFFD]")
HTML_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
WHITESPACE_RUN_RE = re.compile(r"[ \t\r\n\u00A0]+")

# Zero-width characters sometimes present in copied Khmer text
ZERO_WIDTH_SPACE = "\u200B"


def normalize_khmer_unicode(text: str | None) -> str:
    """Apply canonical NFC normalization and tidy outer/repeated whitespace.

    Preserves all Khmer letters, vowels, coeng subscripts, diacritics, signs,
    and punctuation so the original reference text is not silently rewritten.
    """
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    normalized = unicodedata.normalize("NFC", text)
    normalized = WHITESPACE_RUN_RE.sub(" ", normalized).strip()
    return normalized


def count_khmer_chars(text: str) -> int:
    """Return number of code points belonging to Khmer Unicode blocks."""
    return len(KHMER_CHAR_RE.findall(text))


def count_visible_chars(text: str) -> int:
    """Return number of non-whitespace, non-ZWSP code points."""
    return sum(1 for ch in text if not ch.isspace() and ch != ZERO_WIDTH_SPACE)


def has_invalid_coeng_sequence(text: str) -> bool:
    """Detect malformed coeng (U+17D2) not followed by a Khmer consonant/independent vowel."""
    for idx, ch in enumerate(text):
        if ch == KHMER_COENG:
            if idx + 1 >= len(text):
                return True
            next_cp = ord(text[idx + 1])
            # Valid subscript base letters sit in U+1780..U+17B3
            if not (0x1780 <= next_cp <= 0x17B3):
                return True
    return False


def validate_khmer_text(text: str, min_khmer_ratio: float = 0.65) -> tuple[bool, str]:
    """Validate whether normalized text is usable Khmer text for dictation.

    Returns (is_valid, reason). Reasons: 'valid', 'empty', 'control_or_replacement',
    'html_or_url', 'no_khmer_chars', 'low_khmer_ratio', 'invalid_coeng'.
    """
    if not text or not text.strip():
        return False, "empty"
    if CONTROL_CHAR_RE.search(text):
        return False, "control_or_replacement"
    if HTML_TAG_RE.search(text) or URL_RE.search(text):
        return False, "html_or_url"

    khmer_count = count_khmer_chars(text)
    if khmer_count == 0:
        return False, "no_khmer_chars"

    visible_count = count_visible_chars(text)
    if visible_count == 0:
        return False, "empty"

    # Count digits/ASCII punctuation separately; allow Khmer text with occasional numbers
    non_punct_visible = sum(
        1
        for ch in text
        if not ch.isspace()
        and ch != ZERO_WIDTH_SPACE
        and unicodedata.category(ch)[0] not in ("P", "S")
    )
    ratio_denom = non_punct_visible if non_punct_visible > 0 else visible_count
    if (khmer_count / ratio_denom) < min_khmer_ratio:
        return False, "low_khmer_ratio"

    if has_invalid_coeng_sequence(text):
        return False, "invalid_coeng"

    return True, "valid"


PURE_KHMER_VOCAB_RE = re.compile(r"^[\u1780-\u17D3\u17D7\u17DD ]+$")


def is_clean_vocabulary_entry(text: str) -> bool:
    """Return True if normalized text is a clean Khmer word or short lexical phrase."""
    if not text:
        return False
    cleaned = text.replace(ZERO_WIDTH_SPACE, " ").strip()
    if any(p in cleaned for p in (KHMER_KHAN, KHMER_BARIYOOSAN, "?", "!", ".", ";", "↘", "↗")):
        return False
    # Exclude single isolated consonants/characters; require pure Khmer script + spaces
    visible = count_visible_chars(cleaned)
    if visible < 2 or visible > 40:
        return False
    if not PURE_KHMER_VOCAB_RE.match(cleaned):
        return False
    tokens = [tok for tok in cleaned.split(" ") if tok]
    return 1 <= len(tokens) <= 3


def compute_text_metrics(text: str) -> dict[str, int]:
    """Compute linguistic complexity indicators for Khmer difficulty assignment."""
    visible_chars = count_visible_chars(text)
    khmer_chars = count_khmer_chars(text)
    coeng_count = text.count(KHMER_COENG)
    sign_count = len(KHMER_SIGN_RE.findall(text))
    clause_breaks = sum(text.count(sep) for sep in (" ", "៖", "ៗ", "«", "»", ","))
    return {
        "visible_chars": visible_chars,
        "khmer_chars": khmer_chars,
        "coeng_count": coeng_count,
        "sign_count": sign_count,
        "clause_breaks": clause_breaks,
    }
