"""Data cleaning, validation, classification, and export for KhmerDictation."""

import hashlib
import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from data_pipeline.config import (
    DDD_ATTRIBUTION,
    DDD_DATASET_ID,
    DDD_LICENSE,
    LEXICON_ATTRIBUTION,
    LEXICON_DATASET_ID,
    LEXICON_LICENSE,
    PROCESSED_DIR,
    RAW_DDD_DIR,
    RAW_LEXICON_DIR,
    PipelineTargets,
)
from data_pipeline.khmer_text import (
    compute_text_metrics,
    count_visible_chars,
    is_clean_vocabulary_entry,
    normalize_khmer_unicode,
    validate_khmer_text,
)

logger = logging.getLogger(__name__)

SENTENCE_MIN_CHARS = 8
SENTENCE_MAX_CHARS = 180

# Non-educational linguistic/typo/slang buckets discovered during khmer-lexicon inspection
EXCLUDED_LEXICON_DOMAINS = frozenset(
    {
        "common_typos_misspellings",
        "prosodic_tone_patterns",
        "punctuation_symbols_critical",
        "phoneme_grapheme_mapping",
        "subword_bpe_units",
        "abbreviations_acronyms",
        "code_switching_patterns",
        "mixed_numerals_patterns",
        "social_media_slang",
        "advanced_social_media_tokenization",
        "sentence_boundaries_segmentation",
        "sandhi_phonological_rules",
        "morphophonological_rules",
        "meta_linguistic_awareness",
        "analogical_reasoning_patterns",
        "collective_reasoning_patterns",
        "contextual_reasoning_patterns",
        "hierarchical_reasoning_patterns",
        "cyclical_reasoning_patterns",
        "emotional_prosody_patterns",
        "gesture_multimodal_communication",
        "register_switching_patterns",
        "frequency_weighted_ngrams",
        "dialectal_variations_regional",
        "gaming_esports_digital",
        "fintech_digital_banking",
        "computational_linguistics_ai",
        "supply_chain_logistics",
        "startup_entrepreneurship",
        "international_diplomacy",
        "buddhist_ceremony_extensive",
        "buddhist_religious",
    }
)


@dataclass
class CleaningStats:
    """Tracks dataset quality control metrics."""

    dataset_name: str
    total_records: int = 0
    valid_records: int = 0
    duplicate_records: int = 0
    empty_records: int = 0
    invalid_khmer_records: int = 0
    length_or_format_filtered: int = 0
    invalid_reasons: Counter = field(default_factory=Counter)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_name": self.dataset_name,
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "duplicate_records": self.duplicate_records,
            "empty_records": self.empty_records,
            "invalid_khmer_records": self.invalid_khmer_records,
            "length_or_format_filtered": self.length_or_format_filtered,
            "invalid_reasons": dict(self.invalid_reasons),
        }


def slugify_category(raw_category: Any, default: str = "general") -> str:
    """Normalize a topic or domain label into a lowercase hyphenated slug."""
    if raw_category is None or (isinstance(raw_category, float) and pd.isna(raw_category)):
        return default
    text = str(raw_category).strip().lower()
    if not text:
        return default
    slug = re.sub(r"[^a-z0-9\u1780-\u17FF]+", "-", text).strip("-")
    return slug or default


def assign_sentence_difficulty(text: str) -> str:
    """Assign beginner, intermediate, or advanced difficulty to a Khmer sentence."""
    metrics = compute_text_metrics(text)
    chars = metrics["visible_chars"]
    coengs = metrics["coeng_count"]
    if chars <= 50 and coengs <= 7:
        return "beginner"
    if chars <= 95 and coengs <= 15:
        return "intermediate"
    return "advanced"


def assign_vocabulary_difficulty(text: str, syllable_count: int | None = None) -> str:
    """Assign difficulty tier to a Khmer vocabulary entry.

    Beginner vocabulary focuses on compact single words (no spaces, <= 10
    visible chars, 1-2 syllables) without nominalization prefixes.
    """
    metrics = compute_text_metrics(text)
    has_space = " " in text
    syl_ok = syllable_count is None or (1 <= syllable_count <= 2)
    if (
        not has_space
        and not text.startswith("ការ")
        and metrics["visible_chars"] <= 10
        and metrics["coeng_count"] <= 2
        and syl_ok
    ):
        return "beginner"
    if metrics["visible_chars"] <= 22 and metrics["coeng_count"] <= 5:
        return "intermediate"
    return "advanced"


def _stable_id(prefix: str, raw_key: str) -> str:
    digest = hashlib.sha1(raw_key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{digest}"


def process_ddd_dataframe(
    df: pd.DataFrame,
    min_chars: int = SENTENCE_MIN_CHARS,
    max_chars: int = SENTENCE_MAX_CHARS,
) -> tuple[pd.DataFrame, CleaningStats]:
    """Clean, validate, deduplicate, and classify DDD Khmer sentence records."""
    if "transcript" not in df.columns:
        raise ValueError(
            f"Expected 'transcript' column in DDD dataset; found: {list(df.columns)}"
        )

    stats = CleaningStats(dataset_name=DDD_DATASET_ID, total_records=len(df))
    seen_texts: set[str] = set()
    cleaned_rows: list[dict[str, Any]] = []

    for idx, row in df.iterrows():
        raw_transcript = row.get("transcript")
        if raw_transcript is None or (isinstance(raw_transcript, float) and pd.isna(raw_transcript)):
            stats.empty_records += 1
            continue

        normalized = normalize_khmer_unicode(str(raw_transcript))
        if not normalized:
            stats.empty_records += 1
            continue

        is_valid, reason = validate_khmer_text(normalized)
        if not is_valid:
            stats.invalid_khmer_records += 1
            stats.invalid_reasons[reason] += 1
            continue

        visible_len = count_visible_chars(normalized)
        if visible_len < min_chars or visible_len > max_chars:
            stats.length_or_format_filtered += 1
            continue

        if normalized in seen_texts:
            stats.duplicate_records += 1
            continue
        seen_texts.add(normalized)

        sentence_id = row.get("sentence_id")
        paragraph_id = row.get("paragraph_id")
        source_record_id = (
            str(sentence_id).strip()
            if sentence_id is not None and not pd.isna(sentence_id) and str(sentence_id).strip()
            else f"row_{idx}"
        )
        # sentence_id is only unique within a paragraph, so key on both to
        # avoid distinct sentences collapsing onto one exercise_id.
        if paragraph_id is not None and not pd.isna(paragraph_id):
            source_record_id = f"{int(paragraph_id)}:{source_record_id}"
        topic = row.get("topic")
        subtopic = row.get("subtopic")
        category = slugify_category(topic)
        difficulty = assign_sentence_difficulty(normalized)
        metrics = compute_text_metrics(normalized)

        cleaned_rows.append(
            {
                "exercise_id": _stable_id("ddd", source_record_id),
                "exercise_type": "sentence",
                "reference_text": normalized,
                "raw_text": str(raw_transcript),
                "difficulty": difficulty,
                "category": category,
                "topic": "" if pd.isna(topic) else str(topic),
                "subtopic": "" if pd.isna(subtopic) else str(subtopic),
                "speaker_id": "" if pd.isna(row.get("speaker_id")) else str(row.get("speaker_id")),
                "paragraph_id": None if pd.isna(paragraph_id) else int(paragraph_id),
                "duration": None if pd.isna(row.get("duration")) else float(row.get("duration")),
                "en_translate": "" if pd.isna(row.get("en_translate")) else str(row.get("en_translate")),
                "visible_chars": metrics["visible_chars"],
                "coeng_count": metrics["coeng_count"],
                "source_dataset": DDD_DATASET_ID,
                "source_record_id": source_record_id,
                "source_license": DDD_LICENSE,
                "source_attribution": DDD_ATTRIBUTION,
                "review_status": "pending_review",
            }
        )

    stats.valid_records = len(cleaned_rows)
    return pd.DataFrame(cleaned_rows), stats


def _resolve_column(columns: list[str], explicit: str | None, candidates: tuple[str, ...], role: str) -> str | None:
    if explicit:
        if explicit not in columns:
            raise ValueError(
                f"Specified {role} column '{explicit}' not in columns: {columns}"
            )
        return explicit
    lower_map = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    return None


def process_lexicon_dataframe(
    df: pd.DataFrame,
    word_col: str | None = None,
    definition_col: str | None = None,
    category_col: str | None = None,
    id_col: str | None = None,
) -> tuple[pd.DataFrame, CleaningStats]:
    """Clean, validate, deduplicate, and classify Khmer Lexicon records.

    Inspects column names dynamically instead of assuming fixed schema names.
    """
    cols = list(df.columns)
    resolved_word = _resolve_column(
        cols, word_col, ("word", "term", "headword", "lexeme", "khmer_word", "entry"), "word"
    )
    if not resolved_word:
        raise ValueError(
            f"Could not determine Khmer word column from inspected schema {cols}. "
            "Pass --lexicon-word-col explicitly."
        )

    resolved_def = _resolve_column(
        cols, definition_col, ("definition", "meaning", "gloss", "description", "def"), "definition"
    )
    resolved_cat = _resolve_column(
        cols, category_col, ("category", "domain", "pos", "part_of_speech", "topic"), "category"
    )
    resolved_id = _resolve_column(cols, id_col, ("id", "entry_id", "record_id"), "id")
    has_domain_col = "domain" in cols
    has_register_col = "register" in cols
    has_syllable_col = "syllable_count" in cols
    has_freq_col = "frequency" in cols

    stats = CleaningStats(dataset_name=LEXICON_DATASET_ID, total_records=len(df))
    seen_words: set[str] = set()
    cleaned_rows: list[dict[str, Any]] = []

    for idx, row in df.iterrows():
        if has_domain_col:
            raw_domain = str(row.get("domain") or "").strip().lower()
            if raw_domain in EXCLUDED_LEXICON_DOMAINS:
                stats.length_or_format_filtered += 1
                continue

        if has_register_col:
            raw_reg = str(row.get("register") or "").strip().lower()
            if raw_reg and raw_reg not in ("neutral", "neutral_standard"):
                stats.length_or_format_filtered += 1
                continue

        raw_word = row.get(resolved_word)
        if raw_word is None or (isinstance(raw_word, float) and pd.isna(raw_word)):
            stats.empty_records += 1
            continue

        normalized = normalize_khmer_unicode(str(raw_word))
        if not normalized:
            stats.empty_records += 1
            continue

        is_valid, reason = validate_khmer_text(normalized, min_khmer_ratio=0.8)
        if not is_valid:
            stats.invalid_khmer_records += 1
            stats.invalid_reasons[reason] += 1
            continue

        if not is_clean_vocabulary_entry(normalized):
            stats.length_or_format_filtered += 1
            continue

        if normalized in seen_words:
            stats.duplicate_records += 1
            continue
        seen_words.add(normalized)

        source_record_id = (
            str(row.get(resolved_id)).strip()
            if resolved_id and not pd.isna(row.get(resolved_id))
            else f"lex_row_{idx}"
        )
        definition_val = ""
        if resolved_def and not pd.isna(row.get(resolved_def)):
            definition_val = normalize_khmer_unicode(str(row.get(resolved_def)))

        category_val = slugify_category(
            row.get(resolved_cat) if resolved_cat else None,
            default="vocabulary",
        )
        syl_val = (
            int(row.get("syllable_count"))
            if has_syllable_col and not pd.isna(row.get("syllable_count"))
            else None
        )
        freq_val = (
            int(row.get("frequency"))
            if has_freq_col and not pd.isna(row.get("frequency"))
            else 0
        )
        difficulty = assign_vocabulary_difficulty(normalized, syllable_count=syl_val)
        metrics = compute_text_metrics(normalized)

        cleaned_rows.append(
            {
                "exercise_id": _stable_id("lex", f"{source_record_id}:{normalized}"),
                "exercise_type": "vocabulary",
                "reference_text": normalized,
                "raw_text": str(raw_word),
                "definition": definition_val,
                "difficulty": difficulty,
                "category": category_val,
                "frequency": freq_val,
                "visible_chars": metrics["visible_chars"],
                "coeng_count": metrics["coeng_count"],
                "source_dataset": LEXICON_DATASET_ID,
                "source_record_id": source_record_id,
                "source_license": LEXICON_LICENSE,
                "source_attribution": LEXICON_ATTRIBUTION,
                "review_status": "pending_review",
            }
        )

    stats.valid_records = len(cleaned_rows)
    return pd.DataFrame(cleaned_rows), stats


def stratified_sample(df: pd.DataFrame, target_count: int, seed: int = 42) -> pd.DataFrame:
    """Sample up to target_count rows evenly across categories without inventing data."""
    if df.empty or target_count <= 0:
        return df.iloc[0:0].copy()
    if len(df) <= target_count:
        return df.copy()

    # Deterministic shuffle then round-robin pick per category for topic diversity
    shuffled = df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    grouped = {
        cat: grp.reset_index(drop=True)
        for cat, grp in shuffled.groupby("category", sort=True)
    }
    selected_indices: list[dict[str, Any]] = []
    pointers = {cat: 0 for cat in grouped}
    categories = sorted(grouped.keys())

    while len(selected_indices) < target_count:
        progressed = False
        for cat in categories:
            if len(selected_indices) >= target_count:
                break
            ptr = pointers[cat]
            grp = grouped[cat]
            if ptr < len(grp):
                selected_indices.append(grp.iloc[ptr].to_dict())
                pointers[cat] = ptr + 1
                progressed = True
        if not progressed:
            break

    return pd.DataFrame(selected_indices)


def _load_raw_lexicon_file(lexicon_dir: Path) -> pd.DataFrame | None:
    if not lexicon_dir.exists():
        return None
    preferred = lexicon_dir / "lexicon_combined.parquet"
    if preferred.is_file():
        return pd.read_parquet(preferred)
    words_parquet = lexicon_dir / "words.parquet"
    if words_parquet.is_file():
        return pd.read_parquet(words_parquet)

    candidates = sorted(
        p
        for p in lexicon_dir.rglob("*")
        if p.is_file()
        and p.suffix.lower() in (".parquet", ".csv", ".jsonl", ".json")
        and p.name not in ("schema.json", "dataset_statistics.json")
    )
    if not candidates:
        return None
    path = candidates[0]
    suffix = path.suffix.lower()
    if suffix == ".parquet":
        return pd.read_parquet(path)
    if suffix == ".csv":
        return pd.read_csv(path)
    return pd.read_json(path, lines=(suffix == ".jsonl"))


def build_quality_report(
    ddd_stats: CleaningStats | None,
    lexicon_stats: CleaningStats | None,
    exercises: list[dict[str, Any]],
    lexicon_status: str,
) -> dict[str, Any]:
    """Build combined data quality report covering all required metrics."""
    by_difficulty = Counter(ex["difficulty"] for ex in exercises)
    by_category = Counter(ex["category"] for ex in exercises)
    by_type = Counter(ex["exercise_type"] for ex in exercises)

    stats_list = [s for s in (ddd_stats, lexicon_stats) if s is not None]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total_records": sum(s.total_records for s in stats_list),
            "valid_records": sum(s.valid_records for s in stats_list),
            "duplicate_records": sum(s.duplicate_records for s in stats_list),
            "empty_records": sum(s.empty_records for s in stats_list),
            "invalid_khmer_records": sum(s.invalid_khmer_records for s in stats_list),
            "length_or_format_filtered": sum(
                s.length_or_format_filtered for s in stats_list
            ),
            "exported_exercises": len(exercises),
        },
        "exported_by_type": dict(by_type),
        "records_by_difficulty": dict(by_difficulty),
        "records_by_category": dict(by_category),
        "datasets": [s.to_dict() for s in stats_list],
        "lexicon_status": lexicon_status,
        "attributions": {
            DDD_DATASET_ID: {"license": DDD_LICENSE, "attribution": DDD_ATTRIBUTION},
            LEXICON_DATASET_ID: {
                "license": LEXICON_LICENSE,
                "attribution": LEXICON_ATTRIBUTION,
            },
        },
    }


def _render_quality_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        "# KhmerDictation Data Quality Report",
        "",
        f"Generated at: `{report['generated_at']}`",
        "",
        "## Overall Summary",
        "",
        f"- **Total raw records inspected**: {s['total_records']}",
        f"- **Valid cleaned records**: {s['valid_records']}",
        f"- **Duplicate records removed**: {s['duplicate_records']}",
        f"- **Empty records removed**: {s['empty_records']}",
        f"- **Invalid Khmer text removed**: {s['invalid_khmer_records']}",
        f"- **Length/format filtered records**: {s['length_or_format_filtered']}",
        f"- **Exported target exercises**: {s['exported_exercises']}",
        f"- **Khmer Lexicon status**: `{report['lexicon_status']}`",
        "",
        "## Exported Exercises by Type",
        "",
    ]
    for k, v in sorted(report["exported_by_type"].items()):
        lines.append(f"- `{k}`: {v}")
    lines.extend(["", "## Exported Exercises by Difficulty", ""])
    for k, v in sorted(report["records_by_difficulty"].items()):
        lines.append(f"- `{k}`: {v}")
    lines.extend(["", "## Exported Exercises by Category", ""])
    for k, v in sorted(report["records_by_category"].items()):
        lines.append(f"- `{k}`: {v}")
    lines.extend(["", "## Per-Dataset Breakdown", ""])
    for ds in report["datasets"]:
        lines.extend(
            [
                f"### `{ds['dataset_name']}`",
                f"- Total: {ds['total_records']}",
                f"- Valid: {ds['valid_records']}",
                f"- Duplicates: {ds['duplicate_records']}",
                f"- Empty: {ds['empty_records']}",
                f"- Invalid Khmer: {ds['invalid_khmer_records']} ({ds['invalid_reasons']})",
                f"- Length/format filtered: {ds['length_or_format_filtered']}",
                "",
            ]
        )
    return "\n".join(lines)


def run_preparation_pipeline(
    raw_ddd_path: Path = RAW_DDD_DIR / "ddd_raw.parquet",
    raw_lexicon_dir: Path = RAW_LEXICON_DIR,
    output_dir: Path = PROCESSED_DIR,
    targets: PipelineTargets = PipelineTargets(),
    lexicon_word_col: str | None = None,
    lexicon_def_col: str | None = None,
    lexicon_cat_col: str | None = None,
) -> dict[str, Any]:
    """Execute full preprocessing pipeline and export CSV, JSON, and quality reports."""
    output_dir.mkdir(parents=True, exist_ok=True)

    ddd_stats: CleaningStats | None = None
    sentences_df = pd.DataFrame()
    if raw_ddd_path.exists():
        raw_ddd_df = pd.read_parquet(raw_ddd_path)
        sentences_df, ddd_stats = process_ddd_dataframe(raw_ddd_df)
    else:
        logger.warning("DDD raw file not found at %s", raw_ddd_path)

    lexicon_stats: CleaningStats | None = None
    vocab_df = pd.DataFrame()
    lex_raw_df = _load_raw_lexicon_file(raw_lexicon_dir)
    if lex_raw_df is not None:
        vocab_df, lexicon_stats = process_lexicon_dataframe(
            lex_raw_df,
            word_col=lexicon_word_col,
            definition_col=lexicon_def_col,
            category_col=lexicon_cat_col,
        )
        lexicon_status = "processed"
    else:
        lexicon_status = (
            "unavailable_gated_missing_raw_files "
            "(accept terms on Hugging Face and set HF_TOKEN to download)"
        )
        logger.warning("Khmer Lexicon raw data not found in %s", raw_lexicon_dir)

    # Select target buckets without inventing missing records
    selected_parts: list[pd.DataFrame] = []
    if not vocab_df.empty:
        beg_vocab = vocab_df[vocab_df["difficulty"] == "beginner"].copy()
        if "frequency" in beg_vocab.columns:
            beg_vocab = beg_vocab.sort_values("frequency", ascending=False)
        selected_parts.append(beg_vocab.head(targets.beginner_vocabulary))

    if not sentences_df.empty:
        for diff, cap in (
            ("beginner", targets.beginner_sentence),
            ("intermediate", targets.intermediate_sentence),
            ("advanced", targets.advanced_sentence),
        ):
            subset = sentences_df[sentences_df["difficulty"] == diff]
            selected_parts.append(stratified_sample(subset, cap))

    selected_df = (
        pd.concat(selected_parts, ignore_index=True)
        if selected_parts
        else pd.DataFrame()
    )

    # Export CSVs (always write stable schema headers)
    sentence_cols = [
        "exercise_id",
        "exercise_type",
        "reference_text",
        "difficulty",
        "category",
        "topic",
        "subtopic",
        "speaker_id",
        "paragraph_id",
        "duration",
        "en_translate",
        "visible_chars",
        "coeng_count",
        "source_dataset",
        "source_record_id",
        "source_license",
        "review_status",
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

    sentences_out = output_dir / "sentences.csv"
    vocab_out = output_dir / "vocabulary.csv"
    (sentences_df[sentence_cols] if not sentences_df.empty else pd.DataFrame(columns=sentence_cols)).to_csv(
        sentences_out, index=False, encoding="utf-8-sig"
    )
    (vocab_df[vocab_cols] if not vocab_df.empty else pd.DataFrame(columns=vocab_cols)).to_csv(
        vocab_out, index=False, encoding="utf-8-sig"
    )

    exercises: list[dict[str, Any]] = []
    if not selected_df.empty:
        for _, row in selected_df.iterrows():
            record: dict[str, Any] = {
                "exercise_id": row["exercise_id"],
                "exercise_type": row["exercise_type"],
                "reference_text": row["reference_text"],
                "difficulty": row["difficulty"],
                "category": row["category"],
                "source_dataset": row["source_dataset"],
                "source_record_id": row["source_record_id"],
                "review_status": row["review_status"],
                "source_license": row["source_license"],
                "source_attribution": row["source_attribution"],
            }
            if row["exercise_type"] == "sentence":
                record["metadata"] = {
                    "topic": row.get("topic", ""),
                    "subtopic": row.get("subtopic", ""),
                    "en_translate": row.get("en_translate", ""),
                }
            else:
                record["metadata"] = {
                    "definition": row.get("definition", ""),
                }
            exercises.append(record)

    exercises_out = output_dir / "exercises.json"
    exercises_out.write_text(
        json.dumps(exercises, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report = build_quality_report(ddd_stats, lexicon_stats, exercises, lexicon_status)
    report_json_out = output_dir / "data_quality_report.json"
    report_md_out = output_dir / "data_quality_report.md"
    report_json_out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    report_md_out.write_text(_render_quality_markdown(report), encoding="utf-8")

    return {
        "sentences_csv": str(sentences_out),
        "vocabulary_csv": str(vocab_out),
        "exercises_json": str(exercises_out),
        "report_json": str(report_json_out),
        "report_md": str(report_md_out),
        "report": report,
    }
