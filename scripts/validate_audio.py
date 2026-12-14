"""CLI entrypoint to validate generated Khmer TTS WAV files."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tts_pipeline.synthesizer import DEFAULT_AUDIO_DIR
from tts_pipeline.validator import validate_audio_directory


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate generated KhmerDictation audio files."
    )
    parser.add_argument("--audio-dir", type=Path, default=DEFAULT_AUDIO_DIR)
    args = parser.parse_args()

    report = validate_audio_directory(args.audio_dir)
    print(
        json.dumps(
            {
                "total_files": report["total_files"],
                "valid_files": report["valid_files"],
                "invalid_files": report["invalid_files"],
                "warning_count": report.get("warning_count", 0),
            },
            indent=2,
        )
    )
    return 0 if report["invalid_files"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
