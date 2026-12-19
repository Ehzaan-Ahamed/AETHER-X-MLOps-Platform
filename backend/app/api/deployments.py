"""Module 5 — deployment engine."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.models import Deployment, ModelVersion, User
from app.schemas.deployment import DeploymentCreate, DeploymentOut, DeploymentStatus
from app.services import deployment_service

router = APIRouter(prefix="/deployments", tags=["Deployments"])


def _serialize(deployment: Deployment) -> dict[str, Any]:
    version = deployment.model_version
    return {
        "id": deployment.id,
        "model_version_id": deployment.model_version_id,
        "model_id": version.model_id if version else None,
        "model_name": version.model.name if version and version.model else None,
        "version": version.version if version else None,
        "algorithm": version.algorithm if version else None,
        "task_type": version.model.task_type if version and version.model else None,
        "environment": deployment.environment,
        "status": deployment.status,
        "notes": deployment.notes,
        "activated_at": deployment.activated_at.isoformat(),
        "deactivated_at": deployment.deactivated_at.isoformat() if deployment.deactivated_at else None,
        "metrics": version.metrics if version else None,
    }


@router.post("", response_model=DeploymentOut, status_code=201)
def create_deployment(
    payload: DeploymentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> Deployment:
    return deployment_service.activate(
        db, payload.model_version_id, user, notes=payload.notes, environment=payload.environment
    )


@router.get("")
def list_deployments(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> list[dict[str, Any]]:
    rows = db.scalars(select(Deployment).order_by(Deployment.activated_at.desc()))
    return [_serialize(d) for d in rows]


@router.get("/status", response_model=DeploymentStatus)
def deployment_status(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> DeploymentStatus:
    deployment = deployment_service.active_deployment(db)
    if deployment is None:
        return DeploymentStatus(active=False)
    version = deployment.model_version
    return DeploymentStatus(
        active=True,
        deployment=DeploymentOut.model_validate(deployment),
        model_name=version.model.name if version and version.model else None,
        version=version.version if version else None,
        algorithm=version.algorithm if version else None,
    )


@router.post("/{deployment_id}/activate", response_model=DeploymentOut)
def activate_existing(
    deployment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> Deployment:
    deployment = db.get(Deployment, deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail=f"Deployment {deployment_id} not found")
    return deployment_service.activate(
        db, deployment.model_version_id, user, notes=f"Re-activated deployment #{deployment_id}"
    )


@router.post("/{deployment_id}/approve", response_model=DeploymentOut)
def approve_deployment(
    deployment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> Deployment:
    """Approve a model version for production (same gate as activation)."""
    deployment = db.get(Deployment, deployment_id)
    if deployment is None:
        raise HTTPException(status_code=404, detail=f"Deployment {deployment_id} not found")
    return deployment_service.activate(
        db, deployment.model_version_id, user, notes=f"Approved deployment #{deployment_id}"
    )


@router.post("/{deployment_id}/rollback", response_model=DeploymentOut)
def rollback(
    deployment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> Deployment:
    return deployment_service.rollback(db, deployment_id, user)
