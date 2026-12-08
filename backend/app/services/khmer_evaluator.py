"""Khmer-aware dictation text normalization, alignment, and CER evaluation."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

import regex

# Invisible zero-width/formatting characters inconsistently emitted by Khmer keyboards
INVISIBLE_FORMAT_CHARS_RE = re.compile(r"[\u200B\u200C\u200D\uFEFF\u00AD]")
WHITESPACE_RUN_RE = re.compile(r"[ \t\r\n\u00A0]+")
SPACE_BEFORE_END_PUNCT_RE = re.compile(r"\s+([។៕?!])")
PUNCT_CHARS_RE = re.compile(r"[។៕?!.,;:\"'“”‘’«»()\[\]{}…]")
SHIFTER_AFTER_VOWEL_RE = re.compile(r"([\u17B7-\u17BD])([\u17C9\u17CA])")

# Human-readable labels for combining marks so missing/wrong diacritics are clear in UI
KHMER_MARK_NAMES: dict[str, str] = {
    "\u17D2": "្ (Coeng subscript)",
    "\u17B6": "ា (Vowel aa)",
    "\u17B7": "ិ (Vowel i)",
    "\u17B8": "ី (Vowel ii)",
    "\u17B9": "ឹ (Vowel oe)",
    "\u17BA": "ឺ (Vowel oeu)",
    "\u17BB": "ុ (Vowel u)",
    "\u17BC": "ូ (Vowel uu)",
    "\u17BD": "ួ (Vowel ua)",
    "\u17BE": "ើ (Vowel ae)",
    "\u17BF": "ឿ (Vowel ya)",
    "\u17C0": "ៀ (Vowel ie)",
    "\u17C1": "េ (Vowel e)",
    "\u17C2": "ែ (Vowel ae)",
    "\u17C3": "ៃ (Vowel ai)",
    "\u17C4": "ោ (Vowel oo)",
    "\u17C5": "ៅ (Vowel au)",
    "\u17C6": "ំ (Nikahit)",
    "\u17C7": "ះ (Reahmuk)",
    "\u17C8": "ៈ (Yuukaleapintu)",
    "\u17C9": "៉ (Muusikatoan)",
    "\u17CA": "៊ (Triisap)",
    "\u17CB": "់ (Bantoc)",
    "\u17CC": "៌ (Robat)",
    "\u17CD": "៍ (Toandakhiat)",
    "\u17CE": "៎ (Kakabat)",
    "\u17CF": "៏ (Ahsda)",
    "\u17D0": "័ (Samyok Sannya)",
    "\u17D1": "៑ (Viriam)",
    "\u17DD": "៝ (Atthacan)",
}


def describe_char(ch: str) -> str:
    """Return a readable label for Khmer combining marks or regular characters."""
    if ch in KHMER_MARK_NAMES:
        return KHMER_MARK_NAMES[ch]
    if ch == " ":
        return "[space]"
    return ch


def normalize_khmer_text(
    text: str | None,
    ignore_punctuation: bool = False,
) -> str:
    """Normalize Khmer text consistently while preserving meaningful signs & diacritics.

    Steps:
    1. Canonical NFC Unicode normalization.
    2. Strip invisible zero-width formatting hints (U+200B/200C/200D/FEFF/00AD).
    3. Canonicalize visually identical Khmer sequences:
       - Split vowel េ + ា (U+17C1 U+17B6) -> ោ (U+17C4).
       - Nikahit + aa order ំ + ា (U+17C6 U+17B6) -> ាំ (U+17B6 U+17C6).
       - Register shifter (៉/៊) typed after vowel -> canonical shifter-first order.
    4. Collapse repeated whitespace and trim leading/trailing spaces.
    5. Remove harmless whitespace immediately preceding sentence-end punctuation (។៕?!).
    6. Optionally remove punctuation when ignore_punctuation=True (default False).
    """
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFC", str(text))
    cleaned = INVISIBLE_FORMAT_CHARS_RE.sub("", cleaned)
    cleaned = cleaned.replace("\u17C1\u17B6", "\u17C4")
    cleaned = cleaned.replace("\u17C6\u17B6", "\u17B6\u17C6")
    cleaned = SHIFTER_AFTER_VOWEL_RE.sub(r"\2\1", cleaned)
    cleaned = WHITESPACE_RUN_RE.sub(" ", cleaned).strip()
    cleaned = SPACE_BEFORE_END_PUNCT_RE.sub(r"\1", cleaned)
    if ignore_punctuation:
        cleaned = PUNCT_CHARS_RE.sub("", cleaned)
        cleaned = WHITESPACE_RUN_RE.sub(" ", cleaned).strip()
    return cleaned


def split_grapheme_clusters(text: str) -> list[str]:
    """Split text into Unicode UAX #29 extended grapheme clusters."""
    if not text:
        return []
    return regex.findall(r"\X", text)


@dataclass(frozen=True)
class EditStats:
    """Edit counts and optimal alignment operations between two token sequences."""

    substitutions: int
    deletions: int
    insertions: int
    operations: list[dict[str, Any]]


def align_sequences(ref_seq: list[str], ans_seq: list[str]) -> EditStats:
    """Compute optimal Levenshtein alignment via Wagner-Fischer dynamic programming."""
    n = len(ref_seq)
    m = len(ans_seq)

    dp: list[list[int]] = [[0] * (m + 1) for _ in range(n + 1)]
    back: list[list[str]] = [[""] * (m + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        dp[i][0] = i
        back[i][0] = "delete"
    for j in range(1, m + 1):
        dp[0][j] = j
        back[0][j] = "insert"

    for i in range(1, n + 1):
        r_tok = ref_seq[i - 1]
        for j in range(1, m + 1):
            a_tok = ans_seq[j - 1]
            if r_tok == a_tok:
                dp[i][j] = dp[i - 1][j - 1]
                back[i][j] = "equal"
                continue

            sub_cost = dp[i - 1][j - 1] + 1
            del_cost = dp[i - 1][j] + 1
            ins_cost = dp[i][j - 1] + 1

            best = min(sub_cost, del_cost, ins_cost)
            dp[i][j] = best
            if best == sub_cost:
                back[i][j] = "replace"
            elif best == del_cost:
                back[i][j] = "delete"
            else:
                back[i][j] = "insert"

    ops: list[dict[str, Any]] = []
    subs = dels = ins = 0
    i, j = n, m
    while i > 0 or j > 0:
        op = back[i][j]
        if op == "equal":
            ops.append(
                {
                    "op": "equal",
                    "ref_char": ref_seq[i - 1],
                    "ans_char": ans_seq[j - 1],
                    "ref_index": i - 1,
                    "ans_index": j - 1,
                }
            )
            i -= 1
            j -= 1
        elif op == "replace":
            subs += 1
            ops.append(
                {
                    "op": "replace",
                    "ref_char": ref_seq[i - 1],
                    "ans_char": ans_seq[j - 1],
                    "ref_index": i - 1,
                    "ans_index": j - 1,
                }
            )
            i -= 1
            j -= 1
        elif op == "delete":
            dels += 1
            ops.append(
                {
                    "op": "delete",
                    "ref_char": ref_seq[i - 1],
                    "ans_char": None,
                    "ref_index": i - 1,
                    "ans_index": None,
                }
            )
            i -= 1
        else:
            ins += 1
            ops.append(
                {
                    "op": "insert",
                    "ref_char": None,
                    "ans_char": ans_seq[j - 1],
                    "ref_index": None,
                    "ans_index": j - 1,
                }
            )
            j -= 1

    ops.reverse()
    return EditStats(
        substitutions=subs,
        deletions=dels,
        insertions=ins,
        operations=ops,
    )


def _compute_cer_and_accuracy(
    subs: int, dels: int, ins: int, ref_len: int, ans_len: int
) -> tuple[float, float]:
    if ref_len == 0:
        if ans_len == 0:
            return 0.0, 100.0
        return 100.0, 0.0
    cer = round(((subs + dels + ins) / ref_len) * 100.0, 2)
    accuracy = round(max(0.0, 100.0 - cer), 2)
    return cer, accuracy


def evaluate_dictation(
    reference_text: str,
    submitted_answer: str,
    ignore_punctuation: bool = False,
) -> dict[str, Any]:
    """Evaluate a student's typed Khmer dictation against the reference text.

    Primary CER uses NFC-normalized Unicode code points so individual Khmer
    diacritics, dependent vowels, and coeng subscripts receive accurate partial
    credit and precise error reporting. Also reports UAX #29 grapheme cluster
    metrics for visual comparison.
    """
    norm_ref = normalize_khmer_text(reference_text, ignore_punctuation=ignore_punctuation)
    norm_ans = normalize_khmer_text(submitted_answer, ignore_punctuation=ignore_punctuation)

    ref_chars = list(norm_ref)
    ans_chars = list(norm_ans)
    edit = align_sequences(ref_chars, ans_chars)
    cer, accuracy = _compute_cer_and_accuracy(
        edit.substitutions,
        edit.deletions,
        edit.insertions,
        len(ref_chars),
        len(ans_chars),
    )

    # Secondary grapheme-cluster metrics for visual character insight
    ref_clusters = split_grapheme_clusters(norm_ref)
    ans_clusters = split_grapheme_clusters(norm_ans)
    cluster_edit = align_sequences(ref_clusters, ans_clusters)
    cluster_cer, cluster_acc = _compute_cer_and_accuracy(
        cluster_edit.substitutions,
        cluster_edit.deletions,
        cluster_edit.insertions,
        len(ref_clusters),
        len(ans_clusters),
    )

    correct_chars: list[dict[str, Any]] = []
    incorrect_chars: list[dict[str, Any]] = []
    missing_chars: list[dict[str, Any]] = []
    additional_chars: list[dict[str, Any]] = []

    for step in edit.operations:
        op = step["op"]
        if op == "equal":
            correct_chars.append(
                {
                    "char": step["ref_char"],
                    "label": describe_char(step["ref_char"]),
                    "ref_index": step["ref_index"],
                }
            )
        elif op == "replace":
            incorrect_chars.append(
                {
                    "expected": step["ref_char"],
                    "expected_label": describe_char(step["ref_char"]),
                    "actual": step["ans_char"],
                    "actual_label": describe_char(step["ans_char"]),
                    "ref_index": step["ref_index"],
                    "ans_index": step["ans_index"],
                }
            )
        elif op == "delete":
            missing_chars.append(
                {
                    "expected": step["ref_char"],
                    "expected_label": describe_char(step["ref_char"]),
                    "ref_index": step["ref_index"],
                }
            )
        elif op == "insert":
            additional_chars.append(
                {
                    "actual": step["ans_char"],
                    "actual_label": describe_char(step["ans_char"]),
                    "ans_index": step["ans_index"],
                }
            )

    return {
        "reference_text": reference_text,
        "submitted_answer": submitted_answer,
        "normalized_reference": norm_ref,
        "normalized_answer": norm_ans,
        "reference_length": len(ref_chars),
        "substitutions": edit.substitutions,
        "deletions": edit.deletions,
        "insertions": edit.insertions,
        "cer": cer,
        "accuracy": accuracy,
        "error_details": {
            "comparison_unit": "unicode_code_point",
            "correct_count": len(correct_chars),
            "correct_characters": correct_chars,
            "incorrect_characters": incorrect_chars,
            "missing_characters": missing_chars,
            "additional_characters": additional_chars,
            "alignment": edit.operations,
            "grapheme_summary": {
                "reference_graphemes": len(ref_clusters),
                "answer_graphemes": len(ans_clusters),
                "grapheme_cer": cluster_cer,
                "grapheme_accuracy": cluster_acc,
            },
        },
    }
