"""Configuration and attribution constants for dataset preparation."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

RAW_DIR = PROJECT_ROOT / "data" / "raw"
RAW_DDD_DIR = RAW_DIR / "ddd"
RAW_LEXICON_DIR = RAW_DIR / "lexicon"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

DDD_DATASET_ID = (
    "KrorngAI/DDD-Cambodia-khmer-speech-dataset-parquet-000-159-en-translate"
)
DDD_LICENSE = "CC-BY-SA-4.0"
DDD_ATTRIBUTION = (
    "Digital Divide Data Cambodia (DDD-Cambodia); English translations via "
    "TranslateKH (KHUN Kimang, KrorngAI/DDD-Cambodia-khmer-speech-dataset-parquet-000-159-en-translate)."
)
DDD_TEXT_COLUMNS = [
    "transcript",
    "topic",
    "subtopic",
    "speaker_id",
    "paragraph_id",
    "sentence_id",
    "duration",
    "en_translate",
]

LEXICON_DATASET_ID = "khopilot/khmer-lexicon"
LEXICON_LICENSE = "CC-BY-4.0"
LEXICON_ATTRIBUTION = "khopilot/khmer-lexicon (CC-BY-4.0)"


@dataclass(frozen=True)
class PipelineTargets:
    """Target exercise counts per bucket (upper caps, never fabricated)."""

    beginner_vocabulary: int = 500
    beginner_sentence: int = 500
    intermediate_sentence: int = 500
    advanced_sentence: int = 500


def get_hf_token() -> str | None:
    """Return Hugging Face token from environment if configured and non-empty."""
    token = os.environ.get("HF_TOKEN", "").strip()
    return token or None
