"""Import prepared exercises.json and optional audio manifest into PostgreSQL."""

import argparse
import json
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.services.seed_service import import_exercises_to_db  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Seed PostgreSQL with processed exercises and audio metadata."
    )
    parser.add_argument(
        "--exercises-json",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed" / "exercises.json",
    )
    parser.add_argument(
        "--manifest-json",
        type=Path,
        default=PROJECT_ROOT / "audio" / "generated" / "manifest.json",
    )
    parser.add_argument(
        "--activate-all",
        action="store_true",
        help="Mark imported exercises active even if review_status is pending_review.",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        stats = import_exercises_to_db(
            db=db,
            exercises_json_path=args.exercises_json,
            manifest_json_path=args.manifest_json,
            audio_dir=PROJECT_ROOT / "audio" / "generated",
            activate_all=args.activate_all,
        )
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
