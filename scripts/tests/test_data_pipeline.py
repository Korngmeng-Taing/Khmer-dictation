"""Unit tests for the KhmerDictation dataset preparation pipeline."""

import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from data_pipeline.khmer_text import (
    count_visible_chars,
    has_invalid_coeng_sequence,
    is_clean_vocabulary_entry,
    normalize_khmer_unicode,
    validate_khmer_text,
)
from data_pipeline.prepare_exercises import (
    assign_sentence_difficulty,
    process_ddd_dataframe,
    process_lexicon_dataframe,
    run_preparation_pipeline,
)
from data_pipeline.config import PipelineTargets
from data_pipeline.download_datasets import download_lexicon_dataset
from data_pipeline.schema_inspector import GatedDatasetError


def test_normalize_khmer_unicode_preserves_diacritics_and_cleans_whitespace() -> None:
    """NFC normalization preserves Khmer signs while collapsing extra whitespace."""
    # NFD-like decomposed vs composed check & meaningful signs preserved
    raw = "  សួស្តី\u200b   កាំភ្លើង   និង\tផ្ទះ។  "
    norm = normalize_khmer_unicode(raw)
    assert norm == "សួស្តី\u200b កាំភ្លើង និង ផ្ទះ។"
    assert "ំ" in norm
    assert "ះ" in norm


def test_validate_khmer_text_detects_invalid_and_valid_inputs() -> None:
    """Validation rejects empty, non-Khmer, HTML, replacement chars, and bad coeng."""
    assert validate_khmer_text("") == (False, "empty")
    assert validate_khmer_text("Hello world") == (False, "no_khmer_chars")
    assert validate_khmer_text("<p>សួស្តី</p>") == (False, "html_or_url")
    assert validate_khmer_text("សួស្តី\uFFFD") == (False, "control_or_replacement")
    assert has_invalid_coeng_sequence("ក\u17D2") is True
    assert validate_khmer_text("ក\u17D2") == (False, "invalid_coeng")
    assert validate_khmer_text("ថ្ងៃនេះអាកាសធាតុល្អណាស់។") == (True, "valid")


def test_is_clean_vocabulary_entry_filters_sentences() -> None:
    """Vocabulary filter keeps single words/short phrases and drops sentences."""
    assert is_clean_vocabulary_entry("សៀវភៅ") is True
    assert is_clean_vocabulary_entry("ប្រទេស កម្ពុជា") is True
    assert is_clean_vocabulary_entry("នេះជាប្រយោគមួយ។") is False
    assert is_clean_vocabulary_entry("ក" * 45) is False


def test_process_ddd_dataframe_quality_counts_and_classification() -> None:
    """DDD processor tracks empty, invalid, length-filtered, duplicate, and valid rows."""
    df = pd.DataFrame(
        [
            {
                "transcript": "ថ្ងៃនេះអាកាសធាតុល្អណាស់។",
                "topic": "Weather",
                "subtopic": "Daily",
                "speaker_id": "s1",
                "paragraph_id": 1,
                "sentence_id": "sent_1",
                "duration": 2.5,
                "en_translate": "Today the weather is very nice.",
            },
            {
                # Duplicate after whitespace normalization
                "transcript": "  ថ្ងៃនេះអាកាសធាតុល្អណាស់។  ",
                "topic": "Weather",
                "subtopic": "Daily",
                "speaker_id": "s2",
                "paragraph_id": 1,
                "sentence_id": "sent_2",
                "duration": 2.4,
                "en_translate": "Today the weather is very nice.",
            },
            {
                "transcript": None,
                "topic": "General",
                "subtopic": "",
                "speaker_id": "s3",
                "paragraph_id": 1,
                "sentence_id": "sent_3",
                "duration": 1.0,
                "en_translate": "",
            },
            {
                "transcript": "Not Khmer text at all",
                "topic": "General",
                "subtopic": "",
                "speaker_id": "s4",
                "paragraph_id": 1,
                "sentence_id": "sent_4",
                "duration": 1.0,
                "en_translate": "",
            },
            {
                # Too short (< 8 visible chars)
                "transcript": "សួស្តី",
                "topic": "Greetings",
                "subtopic": "",
                "speaker_id": "s5",
                "paragraph_id": 1,
                "sentence_id": "sent_5",
                "duration": 0.9,
                "en_translate": "Hello",
            },
        ]
    )

    cleaned, stats = process_ddd_dataframe(df)
    assert stats.total_records == 5
    assert stats.valid_records == 1
    assert stats.duplicate_records == 1
    assert stats.empty_records == 1
    assert stats.invalid_khmer_records == 1
    assert stats.length_or_format_filtered == 1

    row = cleaned.iloc[0]
    assert row["exercise_type"] == "sentence"
    assert row["category"] == "weather"
    assert row["difficulty"] == "beginner"
    assert row["review_status"] == "pending_review"


def test_assign_sentence_difficulty_tiers() -> None:
    """Difficulty tiers distinguish short, medium, and longer/complex sentences."""
    short = "ខ្ញុំទៅសាលារៀននៅពេលព្រឹក។"
    medium = "នៅក្នុងប្រទេសកម្ពុជា មុខម្ហូបតាមដងផ្លូវមានប្រជាប្រិយភាពយ៉ាងខ្លាំងនៅទីក្រុងភ្នំពេញ។"
    long_sent = (
        "ម្យ៉ាងវិញទៀត អ្នកអាចរកទិញមុខម្ហូបទាំងនោះបានយ៉ាងងាយស្រួលនៅតាមដងផ្លូវ "
        "ទីផ្សារ ទីប្រជុំជន និងនៅតាមតំបន់ទេសចរណ៍នានាក្នុងព្រះរាជាណាចក្រកម្ពុជា។"
    )
    assert count_visible_chars(short) <= 50
    assert assign_sentence_difficulty(short) == "beginner"
    assert assign_sentence_difficulty(medium) == "intermediate"
    assert assign_sentence_difficulty(long_sent) == "advanced"


def test_process_lexicon_dataframe_dynamic_columns() -> None:
    """Lexicon processor resolves inspected column names and cleans entries."""
    df = pd.DataFrame(
        [
            {"id": "1", "term": "សៀវភៅ", "definition": "ក្រដាសចងជាក្បាលសម្រាប់អាន", "domain": "Education"},
            {"id": "2", "term": "សៀវភៅ", "definition": "duplicate", "domain": "Education"},
            {"id": "3", "term": "នេះជាប្រយោគវែង។", "definition": "sentence", "domain": "Education"},
        ]
    )
    cleaned, stats = process_lexicon_dataframe(df)
    assert stats.total_records == 3
    assert stats.valid_records == 1
    assert stats.duplicate_records == 1
    assert stats.length_or_format_filtered == 1
    assert cleaned.iloc[0]["exercise_type"] == "vocabulary"
    assert cleaned.iloc[0]["category"] == "education"


def test_run_preparation_pipeline_exports_expected_files(tmp_path: Path) -> None:
    """End-to-end preparation exports CSVs, exercises.json, and quality reports."""
    raw_ddd = tmp_path / "ddd_raw.parquet"
    pd.DataFrame(
        [
            {
                "transcript": "ថ្ងៃនេះអាកាសធាតុល្អណាស់។",
                "topic": "Weather",
                "subtopic": "Daily",
                "speaker_id": "s1",
                "paragraph_id": 1,
                "sentence_id": "sent_1",
                "duration": 2.5,
                "en_translate": "Nice weather today.",
            },
            {
                "transcript": "នៅក្នុងប្រទេសកម្ពុជា មុខម្ហូបតាមដងផ្លូវមានប្រជាប្រិយភាពយ៉ាងខ្លាំងនៅទីក្រុងភ្នំពេញ។",
                "topic": "Recipes",
                "subtopic": "Street food",
                "speaker_id": "s2",
                "paragraph_id": 1,
                "sentence_id": "sent_2",
                "duration": 5.0,
                "en_translate": "Street food is popular.",
            },
        ]
    ).to_parquet(raw_ddd, index=False)

    lex_dir = tmp_path / "lexicon"
    lex_dir.mkdir()
    pd.DataFrame(
        [
            {"id": "l1", "word": "ទឹក", "definition": "សារធាតុរាវថ្លា", "category": "Nature"},
        ]
    ).to_csv(lex_dir / "lexicon.csv", index=False)

    out_dir = tmp_path / "processed"
    result = run_preparation_pipeline(
        raw_ddd_path=raw_ddd,
        raw_lexicon_dir=lex_dir,
        output_dir=out_dir,
        targets=PipelineTargets(10, 10, 10, 10),
    )

    exercises = json.loads((out_dir / "exercises.json").read_text(encoding="utf-8"))
    assert len(exercises) == 3
    required_keys = {
        "exercise_id",
        "exercise_type",
        "reference_text",
        "difficulty",
        "category",
        "source_dataset",
        "source_record_id",
        "review_status",
    }
    for ex in exercises:
        assert required_keys.issubset(ex.keys())
        assert ex["review_status"] == "pending_review"

    assert (out_dir / "sentences.csv").exists()
    assert (out_dir / "vocabulary.csv").exists()
    assert (out_dir / "data_quality_report.json").exists()
    assert (out_dir / "data_quality_report.md").exists()
    assert result["report"]["summary"]["exported_exercises"] == 3


def test_download_lexicon_requires_hf_token() -> None:
    """Gated lexicon downloader refuses to proceed without HF_TOKEN."""
    with patch("data_pipeline.download_datasets.get_hf_token", return_value=None):
        with pytest.raises(GatedDatasetError):
            download_lexicon_dataset(token=None)
