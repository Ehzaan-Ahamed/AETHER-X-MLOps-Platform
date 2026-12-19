"""Experiment tracking adapter.

Uses MLflow when it is installed and enabled; otherwise it records the run
locally so the platform keeps working on a machine without MLflow.
"""
from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

try:  # optional dependency
    import mlflow

    MLFLOW_AVAILABLE = True
except Exception:  # pragma: no cover - depends on the environment
    mlflow = None  # type: ignore[assignment]
    MLFLOW_AVAILABLE = False


def tracking_backend() -> str:
    return "mlflow" if (MLFLOW_AVAILABLE and settings.MLFLOW_ENABLED) else "local"


def log_run(
    experiment_name: str,
    run_name: str,
    params: dict[str, Any],
    metrics: dict[str, Any],
    artifact_path: str | None = None,
    tags: dict[str, str] | None = None,
) -> str | None:
    """Log a training run. Returns the MLflow run id, or None when unavailable."""
    if not MLFLOW_AVAILABLE or not settings.MLFLOW_ENABLED:
        logger.info("MLflow disabled — run '%s' recorded locally only", run_name)
        return None
    try:
        mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
        mlflow.set_experiment(experiment_name)
        with mlflow.start_run(run_name=run_name) as run:
            flat_params = {k: str(v)[:500] for k, v in params.items()}
            mlflow.log_params(flat_params)
            numeric_metrics = {
                k: float(v)
                for k, v in metrics.items()
                if isinstance(v, (int, float)) and not isinstance(v, bool)
            }
            if numeric_metrics:
                mlflow.log_metrics(numeric_metrics)
            if tags:
                mlflow.set_tags(tags)
            if artifact_path:
                try:
                    mlflow.log_artifact(artifact_path)
                except Exception as exc:  # pragma: no cover
                    logger.warning("MLflow artifact logging failed: %s", exc)
            return run.info.run_id
    except Exception as exc:  # pragma: no cover - never break training for tracking
        logger.warning("MLflow logging failed (%s) — continuing with local registry", exc)
        return None
