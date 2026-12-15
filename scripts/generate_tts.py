"""CLI entrypoint for offline batch Khmer TTS generation using openbmb/VoxCPM2."""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tts_pipeline.synthesizer import (
    DEFAULT_AUDIO_DIR,
    DEFAULT_CFG_VALUE,
    DEFAULT_EXERCISES_JSON,
    DEFAULT_MODEL_ID,
    DEFAULT_STEPS,
    DEFAULT_VOICE_SOURCE,
    VoxCPM2Backend,
    generate_batch_audio,
)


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
    parser.add_argument(
        "--voice-source",
        type=str,
        default=DEFAULT_VOICE_SOURCE,
        choices=["woman-1", "woman-2", "man-1"],
        help="Curated Khmer voice to clone for the whole batch (pick after auditioning).",
    )
    parser.add_argument(
        "--ref-wav",
        type=Path,
        default=None,
        help="Custom reference WAV for cloning (requires --prompt-text).",
    )
    parser.add_argument(
        "--prompt-text",
        type=str,
        default=None,
        help="Exact Khmer transcript spoken in --ref-wav.",
    )
    parser.add_argument(
        "--lora-weights",
        type=str,
        default=None,
        help="Optional LoRA checkpoint file or directory; a neighboring lora_config.json is loaded automatically.",
    )
    parser.add_argument("--lora-r", type=int, default=64, help="LoRA rank (must match the adapter).")
    parser.add_argument("--lora-alpha", type=int, default=128, help="LoRA alpha (must match the adapter).")
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument(
        "--lora-targets",
        type=str,
        default="lm,dit",
        help="Comma-separated LoRA targets: lm,dit,proj.",
    )
    parser.add_argument("--cfg-value", type=float, default=DEFAULT_CFG_VALUE)
    parser.add_argument("--steps", type=int, default=DEFAULT_STEPS)
    parser.add_argument("--seed", type=int, default=42, help="Base random seed for reproducible generation.")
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

    backend = VoxCPM2Backend(
        model_id=args.model_id,
        device=args.device,
        cfg_value=args.cfg_value,
        inference_timesteps=args.steps,
        voice_source=args.voice_source,
        ref_wav_path=args.ref_wav,
        prompt_text=args.prompt_text,
        lora_weights_path=args.lora_weights,
        lora_r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        lora_enable_lm="lm" in {t.strip() for t in args.lora_targets.split(",")},
        lora_enable_dit="dit" in {t.strip() for t in args.lora_targets.split(",")},
        lora_enable_proj="proj" in {t.strip() for t in args.lora_targets.split(",")},
    )
    summary = generate_batch_audio(
        exercises=exercises,
        backend=backend,
        audio_dir=args.audio_dir,
        force=args.force,
        seed=args.seed,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
