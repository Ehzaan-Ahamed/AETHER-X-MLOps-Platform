"""Module 5 — prediction serving."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.models import User
from app.schemas.deployment import FeedbackRequest, PredictRequest, PredictResponse
from app.services import deployment_service

router = APIRouter(tags=["Predictions"])


@router.post("/predict", response_model=PredictResponse)
def predict(
    payload: PredictRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
) -> dict[str, Any]:
    if len(payload.records) > settings.MAX_PREDICTION_BATCH:
        raise HTTPException(
            status_code=413,
            detail=f"Batch too large. Send at most {settings.MAX_PREDICTION_BATCH} records per request.",
        )
    deployment = deployment_service.resolve_deployment(
        db, deployment_id=payload.deployment_id, model_version_id=payload.model_version_id
    )
    return deployment_service.predict(db, payload.records, deployment)


@router.post("/predict/feedback")
def submit_feedback(
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
) -> dict[str, Any]:
    """Attach ground-truth labels so live performance can be measured."""
    from app.models import Prediction

    first = db.get(Prediction, payload.items[0].prediction_id)
    if first is None:
        raise HTTPException(status_code=404, detail="Prediction not found")
    version = first.deployment.model_version if first.deployment else None
    task_type = version.model.task_type if version and version.model else "classification"
    updated = deployment_service.record_feedback(
        db, [(item.prediction_id, item.actual) for item in payload.items], task_type
    )
    return {"updated": updated, "task_type": task_type}
