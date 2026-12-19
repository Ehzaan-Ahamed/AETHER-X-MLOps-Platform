"""Module 6 — continuous model monitoring."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.models import User
from app.schemas.monitoring import DriftReportOut, DriftRunRequest, MonitoringLogOut, MonitoringOverview
from app.services import monitoring_service

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/overview", response_model=MonitoringOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(get_current_user)) -> dict[str, Any]:
    return monitoring_service.overview(db)


@router.get("/metrics")
def metrics(
    deployment_id: int | None = Query(default=None),
    hours: int = Query(default=24, ge=1, le=720),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    return monitoring_service.metrics_series(db, deployment_id, hours)


@router.get("/windows", response_model=list[MonitoringLogOut])
def windows(
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.models import MonitoringLog

    return list(
        db.scalars(select(MonitoringLog).order_by(MonitoringLog.created_at.desc()).limit(limit))
    )


@router.get("/drift", response_model=list[DriftReportOut])
def drift_history(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return monitoring_service.list_drift_reports(db, limit)


@router.post("/drift/run", response_model=DriftReportOut)
def run_drift(
    payload: DriftRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
):
    return monitoring_service.run_drift(db, payload.deployment_id, payload.window_size, user)
