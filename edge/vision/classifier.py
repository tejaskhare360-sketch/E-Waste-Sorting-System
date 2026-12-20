"""Keras model construction and conservative image prediction."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Tuple, Union

import cv2
import numpy as np
import tensorflow as tf

from .dataset import CATEGORIES
from edge.bin_layout import bin_index_for_category

DEFAULT_IMAGE_SIZE = (224, 224)
DEFAULT_CONFIDENCE_THRESHOLD = 0.75
FALLBACK_CATEGORY = "Others"
PathLike = Union[str, Path]
ImageInput = Union[PathLike, np.ndarray]


@dataclass(frozen=True)
class Prediction:
    """Classification result with a separate review fallback category."""

    category: str
    candidate_category: str
    confidence: float
    confidence_threshold: float
    accepted: bool
    needs_review: bool
    confidence_scores: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return {
            **asdict(self),
            "bin_index": bin_index_for_category(self.category),
            "candidate_bin_index": bin_index_for_category(self.candidate_category),
        }


def build_classifier(
    image_size: Tuple[int, int] = DEFAULT_IMAGE_SIZE,
    *,
    learning_rate: float = 1e-3,
) -> tf.keras.Model:
    """Build a five-class CNN without downloading pretrained weights."""
    _validate_image_size(image_size)
    if learning_rate <= 0:
        raise ValueError("learning_rate must be positive")

    augmentation = tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal"),
            tf.keras.layers.RandomRotation(0.05),
            tf.keras.layers.RandomZoom(0.1),
        ],
        name="training_augmentation",
    )

    inputs = tf.keras.Input(shape=(image_size[0], image_size[1], 3), name="image")
    x = augmentation(inputs)
    x = tf.keras.layers.Rescaling(1.0 / 255.0, name="scale_pixels")(x)
    for filters in (32, 64, 128, 192):
        x = tf.keras.layers.Conv2D(
            filters, kernel_size=3, padding="same", use_bias=False
        )(x)
        x = tf.keras.layers.BatchNormalization()(x)
        x = tf.keras.layers.Activation("relu")(x)
        x = tf.keras.layers.MaxPooling2D(pool_size=2)(x)
    x = tf.keras.layers.GlobalAveragePooling2D()(x)
    x = tf.keras.layers.Dropout(0.35)(x)
    x = tf.keras.layers.Dense(128, activation="relu")(x)
    x = tf.keras.layers.Dropout(0.25)(x)
    outputs = tf.keras.layers.Dense(
        len(CATEGORIES), activation="softmax", name="class_probabilities"
    )(x)

    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="ewaste_classifier")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=learning_rate),
        loss=tf.keras.losses.SparseCategoricalCrossentropy(),
        metrics=[tf.keras.metrics.SparseCategoricalAccuracy(name="accuracy")],
    )
    return model


def predict_image(
    model: tf.keras.Model,
    image: ImageInput,
    *,
    image_size: Tuple[int, int] = DEFAULT_IMAGE_SIZE,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
) -> Prediction:
    """Predict a file or OpenCV BGR frame; route low confidence to review.

    Below-threshold predictions use the separate ``Others`` fallback and set
    ``needs_review=True``. The model's top-ranked trained class is retained as
    ``candidate_category`` for inspection. ``Others`` is not a model output.
    """
    if not 0.0 <= confidence_threshold <= 1.0:
        raise ValueError("confidence_threshold must be between 0 and 1")
    _validate_image_size(image_size)

    rgb_image = _load_rgb_image(image, image_size)
    batch = np.expand_dims(rgb_image, axis=0)
    probabilities = np.asarray(model.predict(batch, verbose=0))[0]
    if probabilities.shape != (len(CATEGORIES),):
        raise ValueError(
            f"Model returned {probabilities.size} scores; expected {len(CATEGORIES)}"
        )
    if not np.isfinite(probabilities).all():
        raise ValueError("Model returned non-finite confidence scores")
    if (
        np.any(probabilities < 0.0)
        or np.any(probabilities > 1.0)
        or not np.isclose(probabilities.sum(), 1.0, atol=1e-3)
    ):
        raise ValueError("Model output is not a five-class probability distribution")

    best_index = int(np.argmax(probabilities))
    confidence = float(probabilities[best_index])
    candidate = CATEGORIES[best_index]
    accepted = confidence >= confidence_threshold
    return Prediction(
        category=candidate if accepted else FALLBACK_CATEGORY,
        candidate_category=candidate,
        confidence=confidence,
        confidence_threshold=confidence_threshold,
        accepted=accepted,
        needs_review=not accepted,
        confidence_scores={
            category: float(score)
            for category, score in zip(CATEGORIES, probabilities)
        },
    )


def _load_rgb_image(image: ImageInput, image_size: Tuple[int, int]) -> np.ndarray:
    if isinstance(image, np.ndarray):
        if image.size == 0:
            raise ValueError("Input frame is empty")
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("Input frame must be a three-channel BGR image")
        rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        resized = tf.image.resize(rgb_image, image_size).numpy()
        return resized.astype(np.float32)

    path = Path(image)
    if not path.is_file():
        raise FileNotFoundError(f"Image file does not exist: {path}")
    loaded = tf.keras.utils.load_img(path, target_size=image_size, color_mode="rgb")
    return tf.keras.utils.img_to_array(loaded, dtype="float32")


def _validate_image_size(image_size: Tuple[int, int]) -> None:
    if (
        len(image_size) != 2
        or any(type(dimension) is not int or dimension < 16 for dimension in image_size)
    ):
        raise ValueError("image_size must contain two integer dimensions of at least 16")


def metadata_path(model_path: PathLike) -> Path:
    return Path(str(model_path) + ".metadata.json")


def save_model_metadata(
    model_path: PathLike,
    *,
    image_size: Tuple[int, int],
    confidence_threshold: float,
) -> Path:
    """Store label order and preprocessing settings next to the Keras model."""
    sidecar = metadata_path(model_path)
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "categories": list(CATEGORIES),
        "image_size": list(image_size),
        "confidence_threshold": confidence_threshold,
    }
    sidecar.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return sidecar


def load_model_metadata(model_path: PathLike) -> Dict[str, Any]:
    sidecar = metadata_path(model_path)
    if not sidecar.is_file():
        raise FileNotFoundError(
            f"Model metadata not found: {sidecar}. Train a model with this package."
        )
    metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("Model metadata must be a JSON object")
    if metadata.get("categories") != list(CATEGORIES):
        raise ValueError("Model category order does not match this classifier")
    image_size = metadata.get("image_size")
    if (
        not isinstance(image_size, list)
        or len(image_size) != 2
        or any(type(dimension) is not int or dimension < 1 for dimension in image_size)
    ):
        raise ValueError("Model metadata has an invalid image_size")
    threshold = metadata.get("confidence_threshold")
    if (
        type(threshold) not in (int, float)
        or not np.isfinite(threshold)
        or not 0.0 <= threshold <= 1.0
    ):
        raise ValueError("Model metadata has an invalid confidence_threshold")
    return metadata


def load_trained_model(model_path: PathLike) -> Tuple[tf.keras.Model, Dict[str, Any]]:
    metadata = load_model_metadata(model_path)
    model = tf.keras.models.load_model(model_path, compile=False)
    if model.output_shape[-1] != len(CATEGORIES):
        raise ValueError(
            f"Model output must contain {len(CATEGORIES)} class scores"
        )
    return model, metadata
