"""Unit tests for the custom UTF-8 CSV preparation workflow."""

import json
from pathlib import Path

import pandas as pd
import pytest

from data_pipeline.custom_csv import prepare_custom_csv, process_custom_dataframe


def test_process_custom_dataframe_validates_and_deduplicates() -> None:
    df = pd.DataFrame(
        [
            {
                "exercise_type": "vocabulary",
                "difficulty": "beginner",
                "reference_text": "សៀវភៅ",
                "meaning": "book",
                "review_status": "approved",
            },
            {
                "exercise_type": "vocabulary",
                "difficulty": "beginner",
                "reference_text": "  សៀវភៅ  ",
                "meaning": "duplicate",
                "review_status": "approved",
            },
            {
                "exercise_type": "sentence",
                "difficulty": "intermediate",
                "reference_text": "ថ្ងៃនេះអាកាសធាតុល្អណាស់។",
                "meaning": "Nice weather today.",
            },
            {
                "exercise_type": "invalid_type",
                "difficulty": "beginner",
                "reference_text": "ទឹក",
            },
            {
                "exercise_type": "sentence",
                "difficulty": "beginner",
                "reference_text": "Not Khmer",
            },
            {
                "exercise_type": "vocabulary",
                "difficulty": "beginner",
                "reference_text": "",
            },
        ]
    )

    exercises, stats, rejected = process_custom_dataframe(df)
    assert stats.total_records == 6
    assert stats.valid_records == 2
    assert stats.duplicate_records == 1
    assert stats.invalid_khmer_records == 1
    assert stats.empty_records == 1
    assert stats.length_or_format_filtered == 1
    assert len(rejected) == 4
    assert exercises[0]["exercise_id"].startswith("cust_")
    assert exercises[0]["metadata"]["definition"] == "book"
    assert exercises[1]["metadata"]["en_translate"] == "Nice weather today."
    assert exercises[1]["metadata"]["hint"].startswith("5 words: ថ___")


def test_prepare_custom_csv_exports_files_from_template(tmp_path: Path) -> None:
    csv_path = Path(__file__).resolve().parents[2] / "data" / "curated" / "custom_exercises.template.csv"
    out_dir = tmp_path / "processed"
    result = prepare_custom_csv(csv_path=csv_path, output_dir=out_dir)

    assert result["exported_exercises"] == 6
    assert result["rejected_count"] == 0
    exported = json.loads((out_dir / "exercises.json").read_text(encoding="utf-8"))
    assert len(exported) == 6
    assert (out_dir / "vocabulary.csv").exists()
    assert (out_dir / "sentences.csv").exists()
    assert (out_dir / "data_quality_report.json").exists()


def test_prepare_custom_csv_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        prepare_custom_csv(csv_path=tmp_path / "missing.csv", output_dir=tmp_path)
