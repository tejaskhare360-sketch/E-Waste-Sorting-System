"""Train the e-waste image classifier using a user-provided dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional, Sequence

import tensorflow as tf

from .classifier import (
    DEFAULT_CONFIDENCE_THRESHOLD,
    DEFAULT_IMAGE_SIZE,
    build_classifier,
    save_model_metadata,
)
from .dataset import CATEGORIES, load_datasets


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="output .keras model path")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--image-size", type=int, default=DEFAULT_IMAGE_SIZE[0])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--confidence-threshold",
        type=float,
        default=DEFAULT_CONFIDENCE_THRESHOLD,
        help="abstain below this score; tune using held-out validation data",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.epochs < 1 or args.batch_size < 1 or args.image_size < 16:
        parser.error("epochs and batch-size must be positive; image-size must be >= 16")
    if args.output.suffix != ".keras":
        parser.error("--output must use the .keras extension")
    if not 0.0 <= args.confidence_threshold <= 1.0:
        parser.error("confidence-threshold must be between 0 and 1")

    tf.keras.utils.set_random_seed(args.seed)
    image_size = (args.image_size, args.image_size)
    datasets = load_datasets(
        args.dataset_dir,
        image_size=image_size,
        batch_size=args.batch_size,
        seed=args.seed,
    )
    model = build_classifier(image_size)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    callbacks = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss",
            patience=6,
            restore_best_weights=True,
        )
    ]
    history = model.fit(
        datasets.train,
        validation_data=datasets.validation,
        epochs=args.epochs,
        callbacks=callbacks,
    )
    model.save(args.output)
    sidecar = save_model_metadata(
        args.output,
        image_size=image_size,
        confidence_threshold=args.confidence_threshold,
    )

    final_epoch = {name: float(values[-1]) for name, values in history.history.items()}
    print(
        json.dumps(
            {
                "model": str(args.output),
                "metadata": str(sidecar),
                "categories": list(CATEGORIES),
                "epochs_completed": len(history.epoch),
                "last_epoch_metrics": final_epoch,
                "test_evaluation": (
                    "not run; use edge.vision.evaluate on a held-out test split"
                    if datasets.test is not None
                    else "no test split provided"
                ),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
