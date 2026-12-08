"""CLI entrypoint to validate and export a custom curated Khmer CSV."""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_pipeline.custom_csv import DEFAULT_CUSTOM_CSV, prepare_custom_csv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a custom UTF-8 Khmer CSV and export exercises.json."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_CUSTOM_CSV,
        help="Path to custom UTF-8 CSV (default: data/curated/custom_exercises.csv).",
    )
    args = parser.parse_args()

    result = prepare_custom_csv(csv_path=args.csv)
    print(json.dumps(result["report"]["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
