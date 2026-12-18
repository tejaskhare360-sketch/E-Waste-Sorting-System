"""Classification metrics, including coverage after low-confidence abstention."""

from __future__ import annotations

from typing import Any, Dict, Sequence

import numpy as np
import tensorflow as tf

from .dataset import CATEGORIES


def evaluate_model(
    model: tf.keras.Model,
    dataset: tf.data.Dataset,
    *,
    confidence_threshold: float,
    categories: Sequence[str] = CATEGORIES,
) -> Dict[str, Any]:
    """Evaluate top-class metrics and the threshold-based review policy."""
    if not 0.0 <= confidence_threshold <= 1.0:
        raise ValueError("confidence_threshold must be between 0 and 1")

    true_labels = []
    for _, labels in dataset:
        true_labels.extend(np.asarray(labels).reshape(-1).tolist())
    if not true_labels:
        raise ValueError("Evaluation dataset contains no images")

    probabilities = np.asarray(model.predict(dataset, verbose=0))
    if probabilities.ndim != 2 or probabilities.shape[1] != len(categories):
        raise ValueError(
            f"Model must return a score for each of {len(categories)} categories"
        )
    if not np.isfinite(probabilities).all():
        raise ValueError("Model returned non-finite confidence scores")
    if (
        np.any(probabilities < 0.0)
        or np.any(probabilities > 1.0)
        or not np.allclose(probabilities.sum(axis=1), 1.0, atol=1e-3)
    ):
        raise ValueError("Model outputs must be class probability distributions")
    if probabilities.shape[0] != len(true_labels):
        raise ValueError("Model predictions and evaluation labels have different sizes")

    y_true = np.asarray(true_labels, dtype=np.int64)
    y_pred = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    class_count = len(categories)
    if np.any(y_true < 0) or np.any(y_true >= class_count):
        raise ValueError("Evaluation labels contain an out-of-range class index")

    confusion = np.zeros((class_count, class_count), dtype=np.int64)
    np.add.at(confusion, (y_true, y_pred), 1)
    true_positives = np.diag(confusion).astype(np.float64)
    predicted_counts = confusion.sum(axis=0).astype(np.float64)
    actual_counts = confusion.sum(axis=1).astype(np.float64)
    precision = np.divide(
        true_positives,
        predicted_counts,
        out=np.zeros(class_count, dtype=np.float64),
        where=predicted_counts > 0,
    )
    recall = np.divide(
        true_positives,
        actual_counts,
        out=np.zeros(class_count, dtype=np.float64),
        where=actual_counts > 0,
    )
    f1 = np.divide(
        2 * precision * recall,
        precision + recall,
        out=np.zeros(class_count, dtype=np.float64),
        where=(precision + recall) > 0,
    )

    accepted = confidence >= confidence_threshold
    accepted_count = int(accepted.sum())
    total_count = len(y_true)
    accepted_correct = int((y_pred[accepted] == y_true[accepted]).sum())
    per_class = {}
    for index, category in enumerate(categories):
        per_class[category] = {
            "precision": float(precision[index]),
            "recall": float(recall[index]),
            "f1": float(f1[index]),
            "support": int(actual_counts[index]),
        }

    return {
        "sample_count": total_count,
        "accuracy": float((y_pred == y_true).mean()),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "macro_f1": float(f1.mean()),
        "categories": list(categories),
        "fallback_category": "Others",
        "fallback_requires_review": True,
        "confusion_matrix": confusion.tolist(),
        "per_class": per_class,
        "confidence_threshold": confidence_threshold,
        "accepted_count": accepted_count,
        "rejected_count": total_count - accepted_count,
        "coverage": float(accepted_count / total_count),
        "accepted_accuracy": (
            float(accepted_correct / accepted_count) if accepted_count else None
        ),
    }
