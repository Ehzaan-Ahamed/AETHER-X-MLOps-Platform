"""Prediction, latency and (labelled) performance monitoring.

Performance is computed ONLY from predictions that carry ground-truth labels.
Data drift alone is never reported as a performance drop.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, mean_squared_error, precision_score, recall_score, r2_score

from app.models import Prediction


def prediction_rows(predictions: list[Prediction]) -> pd.DataFrame:
    rows = []
    for p in predictions:
        rows.append(
            {
                "id": p.id,
                "created_at": p.created_at,
                "status": p.status,
                "latency_ms": p.latency_ms,
                "predicted_label": p.predicted_label,
                "predicted_value": p.predicted_value,
                "confidence": p.confidence,
                "actual_label": p.actual_label,
                "actual_value": p.actual_value,
                "model_version_id": p.model_version_id,
            }
        )
    return pd.DataFrame(rows)


def latency_stats(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty or "latency_ms" not in frame:
        return {"avg_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    values = frame["latency_ms"].astype(float)
    return {
        "avg_ms": round(float(values.mean()), 2),
        "p50_ms": round(float(np.percentile(values, 50)), 2),
        "p95_ms": round(float(np.percentile(values, 95)), 2),
        "p99_ms": round(float(np.percentile(values, 99)), 2),
        "max_ms": round(float(values.max()), 2),
    }


def error_stats(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {"total": 0, "errors": 0, "error_rate": 0.0}
    errors = int((frame["status"] != "success").sum())
    total = int(len(frame))
    return {"total": total, "errors": errors, "error_rate": round(errors / total, 4) if total else 0.0}


def prediction_distribution(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {}
    successful = frame[frame["status"] == "success"]
    if successful["predicted_label"].notna().any():
        counts = successful["predicted_label"].astype(str).value_counts().head(10)
        return {"type": "classification", "counts": {str(k): int(v) for k, v in counts.items()}}
    values = pd.to_numeric(successful["predicted_value"], errors="coerce").dropna()
    if values.empty:
        return {}
    return {
        "type": "regression",
        "mean": float(values.mean()),
        "std": float(values.std()) if len(values) > 1 else 0.0,
        "min": float(values.min()),
        "max": float(values.max()),
        "histogram": [int(v) for v in np.histogram(values.to_numpy(dtype=float), bins=10)[0]],
    }


def labelled_performance(frame: pd.DataFrame, task_type: str) -> dict[str, Any] | None:
    """Metrics from predictions whose ground truth has been recorded."""
    if frame.empty:
        return None
    labelled = frame[frame["status"] == "success"].copy()
    if task_type == "classification":
        labelled = labelled[labelled["actual_label"].notna() & labelled["predicted_label"].notna()]
        if labelled.empty:
            return None
        y_true = labelled["actual_label"].astype(str)
        y_pred = labelled["predicted_label"].astype(str)
        average = "binary" if y_true.nunique() == 2 else "weighted"
        return {
            "source": "labelled_predictions",
            "sample_size": int(len(labelled)),
            "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
            "precision": round(float(precision_score(y_true, y_pred, average=average, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, y_pred, average=average, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, y_pred, average=average, zero_division=0)), 4),
        }

    labelled = labelled[labelled["actual_value"].notna() & labelled["predicted_value"].notna()]
    if labelled.empty:
        return None
    y_true = labelled["actual_value"].astype(float)
    y_pred = labelled["predicted_value"].astype(float)
    mse = float(mean_squared_error(y_true, y_pred))
    return {
        "source": "labelled_predictions",
        "sample_size": int(len(labelled)),
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse": round(float(np.sqrt(mse)), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4) if len(labelled) > 1 else None,
    }


def performance_summary(frame: pd.DataFrame, task_type: str) -> dict[str, Any]:
    metrics = labelled_performance(frame, task_type)
    labelled_count = 0
    if not frame.empty:
        labelled_count = int(
            frame["actual_label"].notna().sum() if task_type == "classification" else frame["actual_value"].notna().sum()
        )
    return {
        "task_type": task_type,
        "labelled_samples": labelled_count,
        "metrics": metrics,
        "note": (
            "Metrics computed from predictions that have ground-truth labels."
            if metrics
            else "No labelled predictions yet — record actual outcomes to evaluate live performance."
        ),
    }
