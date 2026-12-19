"""Module 3 — automated machine learning."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.ml_engine.algorithms import ALGORITHM_LABELS, available_algorithms
from app.ml_engine.metrics import DEFAULT_PRIMARY, metric_names
from app.models import Experiment, User
from app.schemas.training import ExperimentOut, ExperimentResults, TrainingStartRequest
from app.services import training_service

router = APIRouter(prefix="/training", tags=["Training"])


@router.get("/options")
def training_options(_: User = Depends(get_current_user)) -> dict[str, Any]:
    """Algorithms and metrics the UI may offer, filtered by what is installed."""
    return {
        "classification": {
            "algorithms": [{"id": a, "label": ALGORITHM_LABELS.get(a, a)} for a in available_algorithms("classification")],
            "metrics": metric_names("classification"),
            "default_metric": DEFAULT_PRIMARY["classification"],
        },
        "regression": {
            "algorithms": [{"id": a, "label": ALGORITHM_LABELS.get(a, a)} for a in available_algorithms("regression")],
            "metrics": metric_names("regression"),
            "default_metric": DEFAULT_PRIMARY["regression"],
        },
    }


@router.post("/start", response_model=ExperimentOut, status_code=202)
def start_training(
    payload: TrainingStartRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
) -> Experiment:
    experiment = training_service.create_experiment(db, payload, user)
    if payload.optuna_trials:
        experiment.results = {**(experiment.results or {}), "optuna_trials": payload.optuna_trials}
        db.commit()
    background.add_task(training_service.run_experiment, experiment.id, payload.model_name, "challenger")
    return experiment


@router.get("", response_model=list[ExperimentOut])
def list_experiments(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Experiment]:
    return list(db.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(limit)))


@router.get("/{experiment_id}/status")
def experiment_status(
    experiment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    experiment = db.get(Experiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail=f"Experiment {experiment_id} not found")
    return training_service.experiment_summary(db, experiment)


@router.get("/{experiment_id}/results", response_model=ExperimentResults)
def experiment_results(
    experiment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ExperimentResults:
    experiment = db.get(Experiment, experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail=f"Experiment {experiment_id} not found")
    return ExperimentResults(
        experiment=ExperimentOut.model_validate(experiment), results=experiment.results
    )
