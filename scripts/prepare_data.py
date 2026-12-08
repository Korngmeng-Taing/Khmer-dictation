"""CLI entrypoint to clean, validate, classify, and export Khmer exercises."""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_pipeline.config import PipelineTargets
from data_pipeline.prepare_exercises import run_preparation_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare cleaned KhmerDictation exercises and quality reports."
    )
    parser.add_argument("--beginner-vocab", type=int, default=500)
    parser.add_argument("--beginner-sentences", type=int, default=500)
    parser.add_argument("--intermediate-sentences", type=int, default=500)
    parser.add_argument("--advanced-sentences", type=int, default=500)
    parser.add_argument("--lexicon-word-col", type=str, default=None)
    parser.add_argument("--lexicon-def-col", type=str, default=None)
    parser.add_argument("--lexicon-cat-col", type=str, default=None)
    args = parser.parse_args()

    targets = PipelineTargets(
        beginner_vocabulary=args.beginner_vocab,
        beginner_sentence=args.beginner_sentences,
        intermediate_sentence=args.intermediate_sentences,
        advanced_sentence=args.advanced_sentences,
    )
    result = run_preparation_pipeline(
        targets=targets,
        lexicon_word_col=args.lexicon_word_col,
        lexicon_def_col=args.lexicon_def_col,
        lexicon_cat_col=args.lexicon_cat_col,
    )
    print(json.dumps(result["report"]["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
