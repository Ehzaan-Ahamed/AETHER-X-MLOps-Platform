"""Module 4 — model registry and version management."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import Model, ModelVersion, User
from app.schemas.registry import (
    ModelCompareRequest,
    ModelDetail,
    ModelOut,
    ModelVersionDetail,
    ModelVersionOut,
)
from app.services import registry_service

router = APIRouter(prefix="/models", tags=["Model registry"])


@router.get("", response_model=list[ModelOut])
def list_models(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> list[Model]:
    return list(db.scalars(select(Model).order_by(Model.created_at.desc())))


@router.post("/compare")
def compare_models(
    payload: ModelCompareRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    if len(payload.version_ids) < 2:
        raise HTTPException(status_code=400, detail="Select at least two model versions to compare.")
    return registry_service.compare(db, payload.version_ids)


@router.get("/{model_id}", response_model=ModelDetail)
def get_model(model_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> Model:
    return registry_service.get_model(db, model_id)


@router.get("/{model_id}/versions", response_model=list[ModelVersionOut])
def list_versions(
    model_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> list[ModelVersion]:
    model = registry_service.get_model(db, model_id)
    return sorted(model.versions, key=lambda v: v.version, reverse=True)


@router.get("/versions/{version_id}", response_model=ModelVersionDetail)
def get_version(
    version_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> ModelVersion:
    return registry_service.get_version(db, version_id)
