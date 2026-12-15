"""Collect OpenSLR 42 (Khmer TTS data) and build a LoRA recordings CSV.

Downloads ``km_kh_male.zip`` from OpenSLR, extracts it under ``data/raw/``
(gitignored), parses ``line_index.tsv`` and writes a CSV consumable by
``prepare_lora_dataset.py``::

    python .\\scripts\\collect_openslr_khmer.py
    python .\\scripts\\prepare_lora_dataset.py --csv data\\curated\\openslr42_recordings.csv

License: CC BY-SA 4.0 (OpenSLR 42, Google LLC, 2016-2018). Keep the attribution
and share derived work under the same license.
"""

import argparse
import csv
import json
import logging
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "openslr42"
DEFAULT_CSV = PROJECT_ROOT / "data" / "curated" / "openslr42_recordings.csv"
SLR42_ZIP_URL = "https://openslr.trmal.net/resources/42/km_kh_male.zip"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("collect_openslr_khmer")


def _download(url: str, dest: Path) -> Path:
    """Download ``url`` to ``dest`` unless it already exists."""
    if dest.exists() and dest.stat().st_size > 0:
        logger.info("Using cached archive %s", dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Downloading %s -> %s", url, dest)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as response, tmp.open("wb") as out:
        while chunk := response.read(1024 * 1024):
            out.write(chunk)
    tmp.replace(dest)
    return dest


def _extract(zip_path: Path, out_dir: Path) -> Path:
    """Extract the archive once and return the extraction directory."""
    marker = out_dir / ".extracted"
    if marker.exists():
        logger.info("Using existing extraction %s", out_dir)
        return out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Extracting %s", zip_path)
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(out_dir)
    marker.write_text("ok", encoding="utf-8")
    return out_dir


def _find_audio(name: str, extracted: Path, wav_root: Path | None) -> Path | None:
    """Resolve a TSV filename to an existing WAV path."""
    direct = extracted / name
    if direct.is_file():
        return direct
    if wav_root is not None:
        candidate = wav_root / Path(name).name
        if candidate.is_file():
            return candidate
    matches = list(extracted.rglob(Path(name).name))
    return matches[0] if matches else None


def collect_openslr_khmer(
    csv_path: Path = DEFAULT_CSV,
    raw_dir: Path = RAW_DIR,
    download: bool = True,
) -> dict:
    """Download/extract SLR42 and write the recordings CSV."""
    zip_path = raw_dir / "km_kh_male.zip"
    if download:
        _download(SLR42_ZIP_URL, zip_path)
    if not zip_path.exists():
        raise FileNotFoundError(f"Missing archive: {zip_path} (run without --no-download)")
    extracted = _extract(zip_path, raw_dir / "km_kh_male")

    index_files = sorted(extracted.rglob("line_index.tsv"))
    if not index_files:
        raise FileNotFoundError("line_index.tsv not found in the extracted archive")
    index_path = index_files[0]
    wav_roots = [p for p in extracted.rglob("wavs") if p.is_dir()]
    wav_root = wav_roots[0] if wav_roots else None

    rows: list[dict[str, str]] = []
    missing = 0
    with index_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("\t", 1)
            if len(parts) != 2:
                parts = line.split(" ", 1)
            if len(parts) != 2:
                continue
            name, transcript = parts[0].strip(), parts[1].strip()
            audio = _find_audio(name, extracted, wav_root)
            if audio is None:
                missing += 1
                continue
            speaker = Path(name).stem.split("_")[0]
            rows.append(
                {
                    "audio_path": str(audio.resolve()),
                    "transcript": transcript,
                    "speaker_id": speaker,
                }
            )

    if not rows:
        raise ValueError("No audio/transcript pairs found in the OpenSLR archive")

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["audio_path", "transcript", "speaker_id"])
        writer.writeheader()
        writer.writerows(rows)

    per_speaker: dict[str, int] = {}
    for row in rows:
        per_speaker[row["speaker_id"]] = per_speaker.get(row["speaker_id"], 0) + 1
    stats = {
        "clips": len(rows),
        "speakers": len(per_speaker),
        "missing_audio": missing,
        "csv": str(csv_path),
        "speaker_clip_counts": dict(sorted(per_speaker.items())),
    }
    logger.info(
        "Wrote %d clips from %d speakers to %s",
        stats["clips"],
        stats["speakers"],
        csv_path,
    )
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download OpenSLR 42 (Khmer) and build a LoRA recordings CSV."
    )
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument(
        "--no-download",
        action="store_true",
        help="Use an already downloaded archive instead of fetching it.",
    )
    args = parser.parse_args()
    stats = collect_openslr_khmer(
        csv_path=args.csv, raw_dir=args.raw_dir, download=not args.no_download
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
