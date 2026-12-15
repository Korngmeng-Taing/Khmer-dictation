"""Prepare a VoxCPM2 LoRA fine-tuning manifest from Khmer audio recordings.

Reads a CSV of ``audio_path,transcript`` pairs (plus optional ``ref_audio`` and
``speaker_id`` columns), normalizes/resamples every clip to 16 kHz mono, filters
invalid rows, splits train/validation, and writes the JSONL manifests expected by
``voxcpm.training``::

    python .\\scripts\\prepare_lora_dataset.py --csv data/curated/lora_recordings.csv

Validate the result with::

    voxcpm validate --manifest data/lora/train.jsonl
"""

import argparse
import csv
import json
import logging
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import soundfile as sf

from data_pipeline.khmer_text import normalize_khmer_unicode, validate_khmer_text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = PROJECT_ROOT / "data" / "curated" / "lora_recordings.csv"
DEFAULT_OUT_DIR = PROJECT_ROOT / "data" / "lora"
TARGET_SAMPLE_RATE = 16_000
MIN_DURATION_S = 1.0
MAX_DURATION_S = 20.0

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("prepare_lora_dataset")


def _resample(audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    """Resample mono float audio to the target rate."""
    if orig_sr == target_sr:
        return audio
    import torch
    import torchaudio

    tensor = torch.from_numpy(audio).unsqueeze(0)
    resampled = torchaudio.functional.resample(tensor, orig_sr, target_sr)
    return resampled.squeeze(0).numpy()


def _load_clip(path: Path) -> tuple[np.ndarray, int] | None:
    """Load a clip as 16 kHz mono float32, or None when unreadable."""
    try:
        audio, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except (RuntimeError, OSError) as exc:
        logger.warning("Skipping unreadable audio %s: %s", path, exc)
        return None
    mono = audio.mean(axis=1)
    return _resample(mono, int(sr), TARGET_SAMPLE_RATE), TARGET_SAMPLE_RATE


def _write_wav(path: Path, audio: np.ndarray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), audio, sample_rate, subtype="PCM_16")


def _resolve_path(raw: str, base: Path) -> Path:
    path = Path(raw.strip())
    return path if path.is_absolute() else (base / path).resolve()


def prepare_lora_dataset(
    csv_path: Path = DEFAULT_CSV,
    out_dir: Path = DEFAULT_OUT_DIR,
    val_fraction: float = 0.1,
    seed: int = 42,
    include_ref_audio: bool = False,
) -> dict[str, Any]:
    """Convert a recordings CSV into train/validation JSONL manifests."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Recordings CSV not found: {csv_path}")
    if not 0.0 <= val_fraction < 0.5:
        raise ValueError("val_fraction must be in [0, 0.5)")

    out_dir.mkdir(parents=True, exist_ok=True)
    clips_dir = out_dir / "clips"
    base = csv_path.parent

    records: list[dict[str, Any]] = []
    seen_texts: set[str] = set()
    stats = {
        "rows": 0,
        "exported": 0,
        "skipped_unreadable": 0,
        "skipped_invalid_text": 0,
        "skipped_duration": 0,
        "skipped_duplicate_text": 0,
    }

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"audio_path", "transcript"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(
                f"CSV must contain columns {sorted(required)}; got {reader.fieldnames}"
            )
        for row in reader:
            stats["rows"] += 1
            raw_audio = (row.get("audio_path") or "").strip()
            raw_text = (row.get("transcript") or "").strip()
            if not raw_audio or not raw_text:
                stats["skipped_invalid_text"] += 1
                continue

            text = normalize_khmer_unicode(raw_text)
            ok, reason = validate_khmer_text(text)
            if not ok or text in seen_texts:
                stats["skipped_invalid_text" if not ok else "skipped_duplicate_text"] += 1
                continue

            src_audio = _resolve_path(raw_audio, base)
            loaded = _load_clip(src_audio)
            if loaded is None:
                stats["skipped_unreadable"] += 1
                continue
            audio, sr = loaded
            duration = len(audio) / sr
            if not MIN_DURATION_S <= duration <= MAX_DURATION_S:
                stats["skipped_duration"] += 1
                continue

            clip_name = f"{len(records):05d}.wav"
            _write_wav(clips_dir / clip_name, audio, sr)
            record: dict[str, Any] = {
                "text": text,
                "audio": str((clips_dir / clip_name).resolve()),
                "dataset_id": 0,
                "duration": round(duration, 3),
            }
            if include_ref_audio and row.get("ref_audio"):
                ref_src = _resolve_path(row["ref_audio"], base)
                ref_loaded = _load_clip(ref_src)
                if ref_loaded is not None:
                    ref_name = f"{len(records):05d}_ref.wav"
                    _write_wav(clips_dir / ref_name, ref_loaded[0], ref_loaded[1])
                    record["ref_audio"] = str((clips_dir / ref_name).resolve())
            if row.get("speaker_id"):
                record["speaker_id"] = row["speaker_id"].strip()
            records.append(record)
            seen_texts.add(text)

    stats["exported"] = len(records)
    if not records:
        raise ValueError("No valid rows left after filtering; check the CSV.")

    rng = random.Random(seed)
    rng.shuffle(records)
    n_val = max(1, int(round(len(records) * val_fraction))) if val_fraction > 0 else 0
    val_records = records[:n_val]
    train_records = records[n_val:] or records[:1]

    def _write_jsonl(path: Path, items: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as handle:
            for item in items:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    _write_jsonl(out_dir / "train.jsonl", train_records)
    if val_records:
        _write_jsonl(out_dir / "val.jsonl", val_records)

    stats.update(
        {
            "train_records": len(train_records),
            "val_records": len(val_records),
            "total_seconds": round(sum(r["duration"] for r in records), 2),
            "train_manifest": str(out_dir / "train.jsonl"),
            "val_manifest": str(out_dir / "val.jsonl") if val_records else None,
        }
    )
    (out_dir / "dataset_report.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logger.info(
        "Wrote %d train / %d val clips (%.1f min) to %s",
        len(train_records),
        len(val_records),
        stats["total_seconds"] / 60,
        out_dir,
    )
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare VoxCPM2 LoRA fine-tuning manifests from Khmer recordings."
    )
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--val-fraction", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--include-ref-audio",
        action="store_true",
        help="Copy the optional ref_audio column into the manifest.",
    )
    args = parser.parse_args()

    stats = prepare_lora_dataset(
        csv_path=args.csv,
        out_dir=args.out_dir,
        val_fraction=args.val_fraction,
        seed=args.seed,
        include_ref_audio=args.include_ref_audio,
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
