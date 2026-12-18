"""Evaluate a trained model on a supplied validation or test split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional, Sequence

from .classifier import load_trained_model
from .dataset import load_split
from .evaluation import evaluate_model


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument(
        "--confidence-threshold",
        type=float,
        default=None,
        help="override the model sidecar threshold",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.batch_size < 1:
        parser.error("batch-size must be positive")

    model, metadata = load_trained_model(args.model)
    threshold = (
        metadata.get("confidence_threshold", 0.75)
        if args.confidence_threshold is None
        else args.confidence_threshold
    )
    if not 0.0 <= threshold <= 1.0:
        parser.error("confidence-threshold must be between 0 and 1")

    dataset = load_split(
        args.dataset_dir / args.split,
        image_size=tuple(metadata["image_size"]),
        batch_size=args.batch_size,
        shuffle=False,
    )
    metrics = evaluate_model(
        model,
        dataset,
        confidence_threshold=threshold,
    )
    metrics["split"] = args.split
    metrics["dataset_dir"] = str(args.dataset_dir / args.split)
    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
