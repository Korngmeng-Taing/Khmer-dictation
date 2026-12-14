"""Loader, validator, and exporter for manually curated custom Khmer CSVs."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from khmernltk import word_tokenize
import pandas as pd

from data_pipeline.config import PROCESSED_DIR, PROJECT_ROOT
from data_pipeline.khmer_text import (
    compute_text_metrics,
    is_clean_vocabulary_entry,
    normalize_khmer_unicode,
    validate_khmer_text,
)
from data_pipeline.prepare_exercises import (
    CleaningStats,
    _render_quality_markdown,
    build_quality_report,
    slugify_category,
)

logger = logging.getLogger(__name__)

DEFAULT_CUSTOM_CSV = PROJECT_ROOT / "data" / "curated" / "custom_exercises.csv"
VALID_TYPES = frozenset({"vocabulary", "sentence"})
VALID_DIFFICULTIES = frozenset({"beginner", "intermediate", "advanced"})
VALID_REVIEW_STATUSES = frozenset({"approved", "pending_review"})


def _stable_custom_id(exercise_type: str, reference_text: str) -> str:
    digest = hashlib.sha1(
        f"{exercise_type}:{reference_text}".encode("utf-8")
    ).hexdigest()[:12]
    return f"cust_{digest}"


def build_sentence_word_hint(text: str) -> str:
    """Build a word count + starting-letter clue without exposing full words."""
    stripped = text.strip()
    trailing = stripped[-1] if stripped and stripped[-1] in {"។", "?", "!"} else ""
    words = [
        w
        for w in word_tokenize(stripped)
        if w.strip() and w not in {"។", "?", "!"}
    ]
    if not words:
        return ""
    initials = "  ".join(f"{w[0]}___" for w in words)
    suffix = f" {trailing}" if trailing else ""
    return f"{len(words)} words: {initials}{suffix}"


def process_custom_dataframe(df: pd.DataFrame) -> tuple[list[dict[str, Any]], CleaningStats, list[dict[str, Any]]]:
    """Validate, normalize, deduplicate, and structure rows from a custom CSV."""
    required = {"exercise_type", "difficulty", "reference_text"}
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise ValueError(
            f"Custom CSV missing required columns {sorted(missing_cols)}. "
            f"Found: {list(df.columns)}"
        )

    stats = CleaningStats(dataset_name="custom_curated_csv", total_records=len(df))
    seen: set[tuple[str, str]] = set()
    exercises: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []

    for idx, row in df.iterrows():
        raw_type = str(row.get("exercise_type") or "").strip().lower()
        raw_diff = str(row.get("difficulty") or "").strip().lower()
        raw_text = row.get("reference_text")

        if raw_text is None or (isinstance(raw_text, float) and pd.isna(raw_text)):
            stats.empty_records += 1
            rejected_rows.append({"row": idx + 2, "reason": "empty"})
            continue

        text = normalize_khmer_unicode(str(raw_text))
        if not text:
            stats.empty_records += 1
            rejected_rows.append({"row": idx + 2, "reason": "empty"})
            continue

        if raw_type not in VALID_TYPES:
            stats.length_or_format_filtered += 1
            rejected_rows.append({"row": idx + 2, "reason": f"invalid_type:{raw_type}"})
            continue

        if raw_diff not in VALID_DIFFICULTIES:
            stats.length_or_format_filtered += 1
            rejected_rows.append({"row": idx + 2, "reason": f"invalid_difficulty:{raw_diff}"})
            continue

        is_valid, reason = validate_khmer_text(text)
        if not is_valid:
            stats.invalid_khmer_records += 1
            stats.invalid_reasons[reason] += 1
            rejected_rows.append({"row": idx + 2, "reason": reason})
            continue

        if raw_type == "vocabulary" and not is_clean_vocabulary_entry(text):
            stats.length_or_format_filtered += 1
            rejected_rows.append({"row": idx + 2, "reason": "invalid_vocabulary_format"})
            continue

        dedup_key = (raw_type, text)
        if dedup_key in seen:
            stats.duplicate_records += 1
            rejected_rows.append({"row": idx + 2, "reason": "duplicate"})
            continue
        seen.add(dedup_key)

        raw_status_value = row.get("review_status")
        raw_status = (
            ""
            if raw_status_value is None
            or (isinstance(raw_status_value, float) and pd.isna(raw_status_value))
            else str(raw_status_value).strip().lower()
        )
        if not raw_status:
            # Missing review flag must never silently activate content.
            review_status = "pending_review"
        elif raw_status in VALID_REVIEW_STATUSES:
            review_status = raw_status
        else:
            stats.length_or_format_filtered += 1
            rejected_rows.append(
                {"row": idx + 2, "reason": f"invalid_review_status:{raw_status}"}
            )
            continue

        raw_cat = row.get("category") if "category" in df.columns else None
        category = slugify_category(
            raw_cat,
            default="vocabulary" if raw_type == "vocabulary" else "sentences",
        )

        raw_meaning = row.get("meaning") if "meaning" in df.columns else None
        meaning = (
            ""
            if raw_meaning is None or (isinstance(raw_meaning, float) and pd.isna(raw_meaning))
            else normalize_khmer_unicode(str(raw_meaning))
        )

        raw_hint = row.get("hint") if "hint" in df.columns else None
        hint = (
            ""
            if raw_hint is None or (isinstance(raw_hint, float) and pd.isna(raw_hint))
            else normalize_khmer_unicode(str(raw_hint))
        )

        metrics = compute_text_metrics(text)
        ex_id = _stable_custom_id(raw_type, text)
        metadata: dict[str, Any] = {}
        if meaning:
            key = "definition" if raw_type == "vocabulary" else "en_translate"
            metadata[key] = meaning
        if hint:
            metadata["hint"] = hint
        elif raw_type == "sentence":
            auto_hint = build_sentence_word_hint(text)
            if auto_hint:
                metadata["hint"] = auto_hint

        exercises.append(
            {
                "exercise_id": ex_id,
                "exercise_type": raw_type,
                "reference_text": text,
                "difficulty": raw_diff,
                "category": category,
                "source_dataset": "custom_curated_csv",
                "source_record_id": f"csv_row_{idx + 2}",
                "review_status": review_status,
                "source_license": "custom_curated",
                "source_attribution": "Custom curated KhmerDictation collection",
                "metadata": metadata,
                "_visible_chars": metrics["visible_chars"],
                "_coeng_count": metrics["coeng_count"],
            }
        )

    stats.valid_records = len(exercises)
    return exercises, stats, rejected_rows


def prepare_custom_csv(
    csv_path: Path = DEFAULT_CUSTOM_CSV,
    output_dir: Path = PROCESSED_DIR,
) -> dict[str, Any]:
    """Read UTF-8 custom CSV and export exercises.json, CSVs, and quality report."""
    if not csv_path.exists():
        raise FileNotFoundError(
            f"Custom CSV not found at {csv_path}. Copy "
            f"'data/curated/custom_exercises.template.csv' to '{csv_path}' and add your items."
        )

    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    raw_exercises, stats, rejected = process_custom_dataframe(df)

    output_dir.mkdir(parents=True, exist_ok=True)
    cleaned_exercises = [
        {k: v for k, v in ex.items() if not k.startswith("_")}
        for ex in raw_exercises
    ]

    exercises_out = output_dir / "exercises.json"
    exercises_out.write_text(
        json.dumps(cleaned_exercises, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    vocab_rows = [
        {
            "exercise_id": ex["exercise_id"],
            "exercise_type": ex["exercise_type"],
            "reference_text": ex["reference_text"],
            "definition": ex["metadata"].get("definition", ""),
            "difficulty": ex["difficulty"],
            "category": ex["category"],
            "visible_chars": ex["_visible_chars"],
            "coeng_count": ex["_coeng_count"],
            "source_dataset": ex["source_dataset"],
            "source_record_id": ex["source_record_id"],
            "source_license": ex["source_license"],
            "review_status": ex["review_status"],
        }
        for ex in raw_exercises
        if ex["exercise_type"] == "vocabulary"
    ]
    sent_rows = [
        {
            "exercise_id": ex["exercise_id"],
            "exercise_type": ex["exercise_type"],
            "reference_text": ex["reference_text"],
            "hint": ex["metadata"].get("hint", ""),
            "difficulty": ex["difficulty"],
            "category": ex["category"],
            "en_translate": ex["metadata"].get("en_translate", ""),
            "visible_chars": ex["_visible_chars"],
            "coeng_count": ex["_coeng_count"],
            "source_dataset": ex["source_dataset"],
            "source_record_id": ex["source_record_id"],
            "source_license": ex["source_license"],
            "review_status": ex["review_status"],
        }
        for ex in raw_exercises
        if ex["exercise_type"] == "sentence"
    ]

    vocab_cols = [
        "exercise_id",
        "exercise_type",
        "reference_text",
        "definition",
        "difficulty",
        "category",
        "visible_chars",
        "coeng_count",
        "source_dataset",
        "source_record_id",
        "source_license",
        "review_status",
    ]
    sent_cols = [
        "exercise_id",
        "exercise_type",
        "reference_text",
        "hint",
        "difficulty",
        "category",
        "en_translate",
        "visible_chars",
        "coeng_count",
        "source_dataset",
        "source_record_id",
        "source_license",
        "review_status",
    ]

    (pd.DataFrame(vocab_rows) if vocab_rows else pd.DataFrame(columns=vocab_cols)).to_csv(
        output_dir / "vocabulary.csv", index=False, encoding="utf-8-sig"
    )
    (pd.DataFrame(sent_rows) if sent_rows else pd.DataFrame(columns=sent_cols)).to_csv(
        output_dir / "sentences.csv", index=False, encoding="utf-8-sig"
    )

    report = build_quality_report(
        ddd_stats=None,
        lexicon_stats=stats,
        exercises=cleaned_exercises,
        lexicon_status="custom_curated_csv",
    )
    report["rejected_rows"] = rejected
    report["attributions"] = {
        "custom_curated_csv": {
            "license": "custom_curated",
            "attribution": "Custom curated KhmerDictation collection",
        }
    }

    (output_dir / "data_quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (output_dir / "data_quality_report.md").write_text(
        _render_quality_markdown(report), encoding="utf-8"
    )
    logger.info(
        "Exported %d custom exercises (%d rejected)",
        len(cleaned_exercises),
        len(rejected),
    )
    return {
        "exercises_json": str(exercises_out),
        "exported_exercises": len(cleaned_exercises),
        "rejected_count": len(rejected),
        "report": report,
    }
