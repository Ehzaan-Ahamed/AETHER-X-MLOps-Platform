"""Evaluation metrics. Regression is never scored with accuracy."""
from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)

CLASSIFICATION_METRICS = ["accuracy", "precision", "recall", "f1", "roc_auc"]
REGRESSION_METRICS = ["mae", "mse", "rmse", "r2"]

# Metrics where a smaller value is better
LOWER_IS_BETTER = {"mae", "mse", "rmse"}

DEFAULT_PRIMARY = {"classification": "f1", "regression": "rmse"}


def _safe_roc_auc(y_true, y_proba, n_classes: int) -> float | None:
    try:
        if y_proba is None:
            return None
        if n_classes == 2:
            return float(roc_auc_score(y_true, y_proba[:, 1]))
        return float(roc_auc_score(y_true, y_proba, multi_class="ovr", average="weighted"))
    except Exception:
        return None


def classification_metrics(model, X_test, y_test, labels: list[str] | None = None) -> dict[str, Any]:
    y_pred = model.predict(X_test)
    average = "binary" if len(np.unique(y_test)) == 2 else "weighted"
    proba = None
    if hasattr(model, "predict_proba"):
        try:
            proba = model.predict_proba(X_test)
        except Exception:
            proba = None

    # y_test / y_pred are label-encoded integers; display names are attached
    # separately by the trainer so the matrix always lines up.
    cm = confusion_matrix(y_test, y_pred).tolist()
    encoded_labels = [str(v) for v in sorted(set(np.unique(y_test)) | set(np.unique(y_pred)))]
    return {
        "accuracy": float(accuracy_score(y_test, y_pred)),
        "precision": float(precision_score(y_test, y_pred, average=average, zero_division=0)),
        "recall": float(recall_score(y_test, y_pred, average=average, zero_division=0)),
        "f1": float(f1_score(y_test, y_pred, average=average, zero_division=0)),
        "roc_auc": _safe_roc_auc(y_test, proba, len(np.unique(y_test))),
        "confusion_matrix": cm,
        "labels": [str(v) for v in (labels if labels and len(labels) == len(cm) else encoded_labels)],
        "support": int(len(y_test)),
    }


def regression_metrics(model, X_test, y_test) -> dict[str, Any]:
    y_pred = model.predict(X_test)
    mse = float(mean_squared_error(y_test, y_pred))
    return {
        "mae": float(mean_absolute_error(y_test, y_pred)),
        "mse": mse,
        "rmse": float(np.sqrt(mse)),
        "r2": float(r2_score(y_test, y_pred)),
        "support": int(len(y_test)),
    }


def compute_metrics(model, X_test, y_test, task_type: str, labels: list[str] | None = None) -> dict[str, Any]:
    if task_type == "classification":
        return classification_metrics(model, X_test, y_test, labels)
    return regression_metrics(model, X_test, y_test)


def metric_names(task_type: str) -> list[str]:
    return list(CLASSIFICATION_METRICS if task_type == "classification" else REGRESSION_METRICS)


def primary_value(metrics: dict[str, Any], primary_metric: str) -> float:
    value = metrics.get(primary_metric)
    if value is None:
        return float("-inf")
    return float(value)


def is_better(candidate: float, reference: float, metric: str) -> bool:
    return candidate < reference if metric in LOWER_IS_BETTER else candidate > reference


def improvement(candidate: float, reference: float, metric: str) -> float:
    """Positive number = candidate is better than reference."""
    return reference - candidate if metric in LOWER_IS_BETTER else candidate - reference
