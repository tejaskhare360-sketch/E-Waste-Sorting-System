"""Dataset loading and input preparation for five-category training."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import tensorflow as tf

CATEGORIES: Tuple[str, ...] = (
    "PCBs",
    "Wires",
    "Cells and Batteries",
    "Plastic Scrap",
    "Scrap Metals",
)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}


@dataclass(frozen=True)
class DatasetSplits:
    train: tf.data.Dataset
    validation: tf.data.Dataset
    test: Optional[tf.data.Dataset]


def load_datasets(
    dataset_dir: Path,
    *,
    image_size: Tuple[int, int] = (224, 224),
    batch_size: int = 32,
    seed: int = 42,
) -> DatasetSplits:
    """Load train/validation datasets and optional test data from folders.

    Each split must have one subdirectory for every entry in ``CATEGORIES``.
    Labels are assigned in the declared category order, regardless of folder
    name sorting.
    """
    root = Path(dataset_dir)
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    _validate_image_size(image_size)

    train = load_split(
        root / "train",
        image_size=image_size,
        batch_size=batch_size,
        shuffle=True,
        seed=seed,
    )
    validation = load_split(
        root / "validation",
        image_size=image_size,
        batch_size=batch_size,
        shuffle=False,
        seed=seed,
    )
    test_dir = root / "test"
    test = (
        load_split(
            test_dir,
            image_size=image_size,
            batch_size=batch_size,
            shuffle=False,
            seed=seed,
        )
        if test_dir.exists()
        else None
    )
    return DatasetSplits(train=train, validation=validation, test=test)


def load_split(
    split_dir: Path,
    *,
    image_size: Tuple[int, int] = (224, 224),
    batch_size: int = 32,
    shuffle: bool = False,
    seed: int = 42,
) -> tf.data.Dataset:
    """Load one validated image-folder split as a prefetched TF dataset."""
    split_dir = Path(split_dir)
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    _validate_image_size(image_size)
    if not split_dir.is_dir():
        raise FileNotFoundError(f"Dataset split directory does not exist: {split_dir}")

    class_directories = {
        child.name for child in split_dir.iterdir() if child.is_dir()
    }
    expected = set(CATEGORIES)
    missing = sorted(expected - class_directories)
    unexpected = sorted(class_directories - expected)
    if missing or unexpected:
        details = []
        if missing:
            details.append("missing category folders: " + ", ".join(missing))
        if unexpected:
            details.append("unexpected folders: " + ", ".join(unexpected))
        raise ValueError(f"Invalid dataset split {split_dir}: {'; '.join(details)}")

    for category in CATEGORIES:
        image_count = sum(
            1
            for path in (split_dir / category).rglob("*")
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
        )
        if image_count == 0:
            raise ValueError(
                f"No supported images found in {split_dir / category}"
            )

    dataset = tf.keras.utils.image_dataset_from_directory(
        str(split_dir),
        labels="inferred",
        label_mode="int",
        class_names=list(CATEGORIES),
        color_mode="rgb",
        batch_size=batch_size,
        image_size=image_size,
        shuffle=shuffle,
        seed=seed,
    )
    return dataset.prefetch(tf.data.AUTOTUNE)


def _validate_image_size(image_size: Tuple[int, int]) -> None:
    if (
        len(image_size) != 2
        or any(type(dimension) is not int or dimension < 16 for dimension in image_size)
    ):
        raise ValueError("image_size must contain two integer dimensions of at least 16")
