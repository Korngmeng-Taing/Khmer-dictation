"""CLI entrypoint for offline batch Khmer TTS generation using VoxPocket-TTS-Khmer."""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tts_pipeline.synthesizer import (
    DEFAULT_AUDIO_DIR,
    DEFAULT_EXERCISES_JSON,
    DEFAULT_MODEL_ID,
    DEFAULT_VOICE_DESIGN,
    VoxPocketBackend,
    generate_batch_audio,
)

DEFAULT_LOG_PATH = DEFAULT_AUDIO_DIR / "generation.log"


def configure_logging(log_file: Path) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, encoding="utf-8"),
        ],
        force=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Batch generate Khmer WAV audio for KhmerDictation exercises."
    )
    parser.add_argument("--exercises-json", type=Path, default=DEFAULT_EXERCISES_JSON)
    parser.add_argument("--audio-dir", type=Path, default=DEFAULT_AUDIO_DIR)
    parser.add_argument("--model-id", type=str, default=DEFAULT_MODEL_ID)
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--voice-design", type=str, default=DEFAULT_VOICE_DESIGN)
    parser.add_argument("--cfg-value", type=float, default=2.0)
    parser.add_argument("--steps", type=int, default=10)
    parser.add_argument("--limit", type=int, default=0, help="Max exercises (0 = all).")
    parser.add_argument(
        "--include-pending",
        action="store_true",
        help="Include pending_review exercises (default generates approved only unless set).",
    )
    parser.add_argument("--force", action="store_true", help="Regenerate existing WAVs.")
    args = parser.parse_args()

    configure_logging(args.audio_dir / "generation.log")
    exercises = json.loads(args.exercises_json.read_text(encoding="utf-8"))
    if not args.include_pending:
        exercises = [ex for ex in exercises if ex.get("review_status") == "approved"]
    if args.limit > 0:
        exercises = exercises[: args.limit]

    if not exercises:
        logging.warning("No matching exercises found to synthesize.")
        return 0

    backend = VoxPocketBackend(
        model_id=args.model_id,
        device=args.device,
        cfg_value=args.cfg_value,
        inference_timesteps=args.steps,
        voice_design=args.voice_design,
    )
    summary = generate_batch_audio(
        exercises=exercises,
        backend=backend,
        audio_dir=args.audio_dir,
        force=args.force,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
