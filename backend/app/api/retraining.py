"""Module 8 — intelligent retraining with human approval."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.models import RetrainingRun, User
from app.schemas.retraining import (
    RetrainingDecisionRequest,
    RetrainingOut,
    RetrainingRecommendRequest,
    RetrainingStartRequest,
)
from app.services import retraining_service

router = APIRouter(prefix="/retraining", tags=["Retraining"])


@router.post("/recommend", response_model=RetrainingOut, status_code=201)
def recommend(
    payload: RetrainingRecommendRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
) -> RetrainingRun:
    return retraining_service.recommend(
        db, payload.model_id, user, payload.incident_id, payload.dataset_id, payload.reason
    )


@router.post("/start", response_model=RetrainingOut, status_code=202)
def start(
    payload: RetrainingStartRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
) -> RetrainingRun:
    run = retraining_service.get_run(db, payload.retraining_id)
    background.add_task(
        retraining_service.run_retraining_job,
        run.id,
        user.id,
        payload.dataset_id,
        payload.algorithms,
        payload.tune,
        payload.optuna_trials,
    )
    run.status = "queued"
    db.commit()
    db.refresh(run)
    return run


@router.get("/history", response_model=list[RetrainingOut])
def history(
    model_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[RetrainingRun]:
    return retraining_service.history(db, model_id, limit)


@router.get("/{retraining_id}", response_model=RetrainingOut)
def get_run(
    retraining_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> RetrainingRun:
    return retraining_service.get_run(db, retraining_id)


@router.post("/{retraining_id}/decision", response_model=RetrainingOut)
def decision(
    retraining_id: int,
    payload: RetrainingDecisionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> RetrainingRun:
    return retraining_service.decide(db, retraining_id, payload.approve, user, payload.notes)
