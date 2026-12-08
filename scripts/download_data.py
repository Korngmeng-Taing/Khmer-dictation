"""CLI entrypoint to download and inspect raw KhmerDictation datasets."""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_pipeline.download_datasets import (
    download_ddd_dataset,
    download_lexicon_dataset,
)
from data_pipeline.schema_inspector import GatedDatasetError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("download_data")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download and inspect KhmerDictation datasets."
    )
    parser.add_argument(
        "--dataset",
        choices=["all", "ddd", "lexicon"],
        default="all",
        help="Which dataset(s) to download.",
    )
    parser.add_argument(
        "--max-ddd-rows",
        type=int,
        default=6000,
        help="Target number of DDD rows to sample across the dataset (datasets_server mode).",
    )
    parser.add_argument(
        "--ddd-mode",
        choices=["parquet", "datasets_server"],
        default="parquet",
        help="How to download DDD text/metadata without audio.",
    )
    parser.add_argument(
        "--max-ddd-shards",
        type=int,
        default=4,
        help="Maximum strided DDD Parquet shards to read in parquet mode (0 = all 34 shards).",
    )
    parser.add_argument(
        "--allow-gated-skip",
        action="store_true",
        help="Continue if gated dataset khopilot/khmer-lexicon lacks HF_TOKEN access.",
    )
    args = parser.parse_args()

    results: dict[str, object] = {}
    if args.dataset in ("all", "ddd"):
        results["ddd"] = download_ddd_dataset(
            max_rows=args.max_ddd_rows,
            max_shards=args.max_ddd_shards,
            mode=args.ddd_mode,
        )

    if args.dataset in ("all", "lexicon"):
        try:
            results["lexicon"] = download_lexicon_dataset()
        except GatedDatasetError as exc:
            logger.error("%s", exc)
            results["lexicon"] = {"status": "blocked_gated", "error": str(exc)}
            if not args.allow_gated_skip:
                print(json.dumps(results, indent=2))
                return 2

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
