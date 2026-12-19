"""Experiment orchestration: create a job, run it in a worker, register the winner."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.base import utcnow
from app.database.session import SessionLocal
from app.ml_engine.algorithms import available_algorithms, label_for
from app.ml_engine.metrics import DEFAULT_PRIMARY, metric_names
from app.ml_engine.trainer import run_training
from app.models import Dataset, Experiment, User
from app.services import dataset_service, registry_service
from app.schemas.training import TrainingStartRequest

logger = get_logger(__name__)


def create_experiment(db: Session, payload: TrainingStartRequest, user: User) -> Experiment:
    dataset = dataset_service.get_dataset(db, payload.dataset_id)

    if payload.target_column not in (dataset.analysis or {}).get("columns", []) and payload.target_column not in [
        c["name"] for c in (dataset.analysis or {}).get("columns", [])
    ]:
        raise HTTPException(status_code=400, detail=f"Target column '{payload.target_column}' not found in the dataset.")

    allowed = available_algorithms(payload.task_type)
    algorithms = payload.algorithms or allowed
    invalid = [a for a in algorithms if a not in allowed]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported algorithm(s) for {payload.task_type}: {', '.join(invalid)}. Available: {', '.join(allowed)}",
        )

    primary_metric = payload.primary_metric or DEFAULT_PRIMARY[payload.task_type]
    if primary_metric not in metric_names(payload.task_type):
        raise HTTPException(
            status_code=400,
            detail=f"Metric '{primary_metric}' is not valid for {payload.task_type}. "
            f"Choose one of: {', '.join(metric_names(payload.task_type))}",
        )

    experiment = Experiment(
        name=payload.experiment_name or f"{dataset.name} · {payload.task_type} · {utcnow():%d %b %H:%M}",
        dataset_id=dataset.id,
        task_type=payload.task_type,
        target_column=payload.target_column,
        primary_metric=primary_metric,
        algorithms=algorithms,
        status="pending",
        progress=0,
        stage_message="queued",
        tune=payload.tune,
        created_by=user.id,
        results={"model_name": payload.model_name} if payload.model_name else None,
    )
    db.add(experiment)
    db.commit()
    db.refresh(experiment)

    dataset.task_type = payload.task_type
    dataset.target_column = payload.target_column
    db.commit()
    return experiment


def run_experiment(experiment_id: int, model_name: str | None = None, role: str = "challenger") -> None:
    """Background worker entry point — uses its own database session."""
    with SessionLocal() as db:
        experiment = db.get(Experiment, experiment_id)
        if experiment is None:
            logger.error("Experiment %s disappeared before it started", experiment_id)
            return

        experiment.status = "running"
        experiment.started_at = utcnow()
        experiment.progress = 1
        experiment.stage_message = "loading dataset"
        db.commit()

        def progress(percent: int, message: str) -> None:
            experiment.progress = max(0, min(100, percent))
            experiment.stage_message = message
            db.commit()

        try:
            dataset = db.get(Dataset, experiment.dataset_id)
            if dataset is None:
                raise RuntimeError("Dataset no longer exists.")
            frame = dataset_service.dataset_frame(dataset)

            outcome = run_training(
                df=frame,
                task_type=experiment.task_type,
                target_column=experiment.target_column,
                algorithms=experiment.algorithms,
                primary_metric=experiment.primary_metric,
                tune=experiment.tune,
                optuna_trials=int((experiment.results or {}).get("optuna_trials", 5)) if experiment.results else 5,
                progress=progress,
            )

            resolved_name = model_name or (experiment.results or {}).get("model_name") or f"{dataset.name} · {experiment.task_type}"
            version = registry_service.register_from_outcome(
                db, experiment, outcome, resolved_name, role=role
            )

            experiment.results = outcome.results
            experiment.results["model_name"] = resolved_name
            experiment.results["model_version_id"] = version.id
            experiment.results["model_id"] = version.model_id
            experiment.results["version"] = version.version
            experiment.status = "completed"
            experiment.progress = 100
            experiment.stage_message = f"completed — best {label_for(outcome.best_algorithm)} v{version.version}"
            experiment.finished_at = utcnow()
            db.commit()
            logger.info("Experiment %s completed (version %s)", experiment_id, version.id)

        except Exception as exc:  # noqa: BLE001 - job must never crash the worker silently
            logger.exception("Experiment %s failed", experiment_id)
            experiment.status = "failed"
            experiment.error_message = str(exc)[:2000]
            experiment.stage_message = "failed"
            experiment.finished_at = utcnow()
            db.commit()


def experiment_summary(db: Session, experiment: Experiment) -> dict[str, Any]:
    return {
        "id": experiment.id,
        "name": experiment.name,
        "status": experiment.status,
        "progress": experiment.progress,
        "stage_message": experiment.stage_message,
        "task_type": experiment.task_type,
        "primary_metric": experiment.primary_metric,
        "error_message": experiment.error_message,
        "created_at": experiment.created_at.isoformat() if experiment.created_at else None,
        "finished_at": experiment.finished_at.isoformat() if experiment.finished_at else None,
        "results": experiment.results,
    }


def recent_experiments(db: Session, limit: int = 10) -> list[Experiment]:
    return list(db.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(limit)))
