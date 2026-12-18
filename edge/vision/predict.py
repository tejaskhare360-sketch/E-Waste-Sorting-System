"""Predict one image with a trained e-waste model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional, Sequence

from .classifier import load_trained_model, predict_image


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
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
    model, metadata = load_trained_model(args.model)
    threshold = (
        metadata.get("confidence_threshold", 0.75)
        if args.confidence_threshold is None
        else args.confidence_threshold
    )
    if not 0.0 <= threshold <= 1.0:
        parser.error("confidence-threshold must be between 0 and 1")

    result = predict_image(
        model,
        args.image,
        image_size=tuple(metadata["image_size"]),
        confidence_threshold=threshold,
    )
    print(json.dumps(result.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
