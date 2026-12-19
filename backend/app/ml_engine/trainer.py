"""Automated ML training: preprocess -> tune -> fit -> evaluate -> compare.

All preprocessing lives inside a Scikit-learn Pipeline, so it is fitted on the
training split only and re-applied unchanged at prediction time (no leakage).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder

from app.core.config import settings
from app.core.logging import get_logger
from app.ml_engine.algorithms import (
    DEFAULT_PARAMS,
    available_algorithms,
    build_estimator,
    label_for,
    param_builder,
)
from app.ml_engine.metrics import (
    DEFAULT_PRIMARY,
    compute_metrics,
    improvement,
    is_better,
    metric_names,
    primary_value,
)
from app.ml_engine.preprocessing import (
    build_preprocessor,
    build_schema_info,
    prune_features,
    split_column_types,
)

logger = get_logger(__name__)

try:  # optional dependency
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    OPTUNA_AVAILABLE = True
except Exception:  # pragma: no cover
    optuna = None  # type: ignore[assignment]
    OPTUNA_AVAILABLE = False

MAX_TRAIN_ROWS = 80_000
SCORING = {
    "accuracy": "accuracy",
    "precision": "precision_weighted",
    "recall": "recall_weighted",
    "f1": "f1_weighted",
    "roc_auc": "roc_auc_ovr_weighted",
    "mae": "neg_mean_absolute_error",
    "mse": "neg_mean_squared_error",
    "rmse": "neg_root_mean_squared_error",
    "r2": "r2",
}
HIGHER_IS_BETTER_SCORES = {"accuracy", "precision", "recall", "f1", "roc_auc", "r2"}


@dataclass
class TrainingOutcome:
    results: dict[str, Any]
    best_pipeline: Pipeline | None = None
    best_algorithm: str = ""
    best_params: dict[str, Any] = field(default_factory=dict)
    schema_info: dict[str, Any] = field(default_factory=dict)
    reference_df: pd.DataFrame | None = None
    X_test: pd.DataFrame | None = None
    y_test: Any = None


ProgressCallback = Callable[[int, str], None]


def _split(df: pd.DataFrame, target_column: str, task_type: str, test_size: float, seed: int):
    frame = df.dropna(subset=[target_column]).copy()
    y_raw = frame[target_column]
    X = frame.drop(columns=[target_column])

    # Drop identifier-like / constant / high-cardinality columns that cannot generalise.
    X, drop_cols = prune_features(X)

    label_encoder: LabelEncoder | None = None
    if task_type == "classification":
        y_raw = y_raw.astype(str)
        label_encoder = LabelEncoder().fit(y_raw)
        y = label_encoder.transform(y_raw)
    else:
        y = pd.to_numeric(y_raw, errors="coerce")
        mask = y.notna()
        X, y = X.loc[mask], y.loc[mask]
        y = y.astype(float)

    stratify = None
    if task_type == "classification":
        counts = pd.Series(y).value_counts()
        if len(counts) > 1 and counts.min() >= 2:
            stratify = y

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=seed, stratify=stratify
    )
    return X_train, X_test, y_train, y_test, label_encoder, drop_cols


def _tune(algorithm: str, task_type: str, X_train, y_train, primary_metric: str, trials: int, seed: int):
    """Optuna tuning on the training split only (cross-validated)."""
    if not OPTUNA_AVAILABLE or trials <= 0:
        return DEFAULT_PARAMS.get(algorithm, {}), False

    scoring = SCORING.get(primary_metric, "accuracy" if task_type == "classification" else "r2")
    n_classes = len(np.unique(y_train))
    cv_folds = int(min(3, max(2, pd.Series(y_train).value_counts().min()))) if task_type == "classification" else 3

    def objective(trial) -> float:
        params = param_builder(algorithm, task_type)(trial)
        pipeline = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor(X_train)),
                ("model", build_estimator(algorithm, task_type, params, seed, n_classes)),
            ]
        )
        try:
            scores = cross_val_score(pipeline, X_train, y_train, cv=cv_folds, scoring=scoring, n_jobs=1)
        except Exception as exc:  # pragma: no cover - algorithm specific
            logger.warning("Trial failed for %s: %s", algorithm, exc)
            return float("-inf")
        mean = float(np.mean(scores))
        return mean if scoring in HIGHER_IS_BETTER_SCORES else -mean

    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=seed))
    study.optimize(objective, n_trials=int(trials), show_progress_bar=False)
    if not study.best_trial or study.best_value == float("-inf"):
        return DEFAULT_PARAMS.get(algorithm, {}), False
    return dict(study.best_params), True


def run_training(
    df: pd.DataFrame,
    task_type: str,
    target_column: str,
    algorithms: list[str] | None = None,
    primary_metric: str | None = None,
    test_size: float = 0.2,
    tune: bool = True,
    optuna_trials: int = 5,
    seed: int | None = None,
    progress: ProgressCallback | None = None,
) -> TrainingOutcome:
    seed = settings.DEFAULT_SEED if seed is None else seed
    primary_metric = primary_metric or DEFAULT_PRIMARY[task_type]
    if primary_metric not in metric_names(task_type):
        raise ValueError(
            f"Metric '{primary_metric}' is not valid for {task_type}. "
            f"Choose one of: {', '.join(metric_names(task_type))}"
        )

    selected = [a for a in (algorithms or available_algorithms(task_type)) if a in available_algorithms(task_type)]
    if not selected:
        raise ValueError("No supported algorithms selected for this task type.")

    if len(df) > MAX_TRAIN_ROWS:
        df = df.sample(n=MAX_TRAIN_ROWS, random_state=seed).reset_index(drop=True)

    if progress:
        progress(5, "Preparing features and target")

    X_train, X_test, y_train, y_test, label_encoder, dropped = _split(
        df, target_column, task_type, test_size, seed
    )
    if len(X_train) < 10:
        raise ValueError("Not enough rows to train (need at least 10 usable rows after cleaning).")

    numeric_cols, categorical_cols = split_column_types(X_train)
    if not numeric_cols and not categorical_cols:
        raise ValueError("No usable feature columns found.")

    n_classes = int(len(np.unique(y_train)))
    target_classes = [str(c) for c in label_encoder.classes_] if label_encoder is not None else []

    candidates: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    best_pipeline: Pipeline | None = None
    total = len(selected)

    for index, algorithm in enumerate(selected, start=1):
        base_pct = 10 + int((index - 1) / total * 75)
        if progress:
            progress(base_pct, f"Training {label_for(algorithm)}")

        started = time.perf_counter()
        params, tuned = ({}, False)
        if tune:
            params, tuned = _tune(algorithm, task_type, X_train, y_train, primary_metric, optuna_trials, seed)

        pipeline = Pipeline(
            steps=[
                ("preprocessor", build_preprocessor(X_train)),
                ("model", build_estimator(algorithm, task_type, params, seed, n_classes)),
            ]
        )
        try:
            pipeline.fit(X_train, y_train)
            metrics = compute_metrics(pipeline, X_test, y_test, task_type, target_classes or None)
            if target_classes and "confusion_matrix" in metrics:
                matrix = metrics["confusion_matrix"]
                if len(matrix) == len(target_classes):
                    metrics["labels"] = target_classes
        except Exception as exc:
            logger.exception("Training failed for %s", algorithm)
            candidates.append(
                {
                    "algorithm": algorithm,
                    "label": label_for(algorithm),
                    "status": "failed",
                    "error": str(exc),
                    "train_seconds": round(time.perf_counter() - started, 2),
                }
            )
            continue

        elapsed = round(time.perf_counter() - started, 2)
        candidate = {
            "algorithm": algorithm,
            "label": label_for(algorithm),
            "status": "completed",
            "params": params,
            "tuned": tuned,
            "metrics": metrics,
            "primary_metric": primary_metric,
            "primary_value": primary_value(metrics, primary_metric),
            "train_seconds": elapsed,
        }
        candidates.append(candidate)

        score = primary_value(metrics, primary_metric)
        if best is None or is_better(
            score, primary_value(best["metrics"], primary_metric), primary_metric
        ):
            best = candidate
            best_pipeline = pipeline

        if progress:
            progress(base_pct + int(75 / total), f"{label_for(algorithm)} complete")

    if best is None or best_pipeline is None:
        raise RuntimeError("Every algorithm failed to train. Check the dataset and target column.")

    ordered = sorted(
        [c for c in candidates if c["status"] == "completed"],
        key=lambda c: c["primary_value"],
        reverse=primary_metric not in {"mae", "mse", "rmse"},
    )

    schema_info = build_schema_info(X_train)
    schema_info["target_classes"] = target_classes
    schema_info["task_type"] = task_type
    schema_info["target_column"] = target_column
    schema_info["dropped_columns"] = [str(c) for c in dropped]

    results = {
        "task_type": task_type,
        "target_column": target_column,
        "primary_metric": primary_metric,
        "selection_rule": (
            f"Highest {primary_metric} on the held-out test set"
            if primary_metric not in {"mae", "mse", "rmse"}
            else f"Lowest {primary_metric} on the held-out test set"
        ),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "feature_count": int(X_train.shape[1]),
        "features": [str(c) for c in X_train.columns],
        "numeric_features": [str(c) for c in numeric_cols],
        "categorical_features": [str(c) for c in categorical_cols],
        "target_classes": target_classes,
        "tuned_with_optuna": bool(tune and OPTUNA_AVAILABLE),
        "candidates": candidates,
        "ranking": [c["algorithm"] for c in ordered],
        "best": {
            "algorithm": best["algorithm"],
            "label": best["label"],
            "params": best["params"],
            "metrics": best["metrics"],
            "primary_metric": primary_metric,
            "primary_value": best["primary_value"],
            "train_seconds": best["train_seconds"],
        },
        "metric_direction": {m: ("lower" if m in {"mae", "mse", "rmse"} else "higher") for m in metric_names(task_type)},
    }
    if progress:
        progress(95, f"Best model: {best['label']}")

    reference = X_train.sample(n=min(len(X_train), 2000), random_state=seed).reset_index(drop=True)

    return TrainingOutcome(
        results=results,
        best_pipeline=best_pipeline,
        best_algorithm=best["algorithm"],
        best_params=best["params"],
        schema_info=schema_info,
        reference_df=reference,
        X_test=X_test,
        y_test=y_test,
    )


def compare_versions(champion: dict[str, Any], challenger: dict[str, Any], metric: str) -> dict[str, Any]:
    """Side-by-side comparison used by the retraining engine and the UI."""
    champ_metrics = champion.get("metrics") or {}
    chal_metrics = challenger.get("metrics") or {}
    NON_METRIC_KEYS = {"support", "sample_size"}
    delta: dict[str, Any] = {}
    for key in sorted(set(champ_metrics) & set(chal_metrics)):
        if key in NON_METRIC_KEYS:
            continue
        if not isinstance(champ_metrics[key], (int, float)) or not isinstance(chal_metrics[key], (int, float)):
            continue
        delta[key] = round(float(chal_metrics[key]) - float(champ_metrics[key]), 4)

    champ_primary = float(champ_metrics.get(metric, 0.0) or 0.0)
    chal_primary = float(chal_metrics.get(metric, 0.0) or 0.0)
    gain = improvement(chal_primary, champ_primary, metric)
    return {
        "metric": metric,
        "champion": champ_metrics,
        "challenger": chal_metrics,
        "delta": delta,
        "primary_gain": round(gain, 4),
        "challenger_better": is_better(chal_primary, champ_primary, metric),
    }
