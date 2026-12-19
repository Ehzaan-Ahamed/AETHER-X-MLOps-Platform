"""Module 7 — intelligent incident investigation."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.models import Incident, User
from app.schemas.incident import IncidentOut, IncidentStatusUpdate
from app.services import incident_service

router = APIRouter(prefix="/incidents", tags=["Incidents"])


@router.get("", response_model=list[IncidentOut])
def list_incidents(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Incident]:
    return incident_service.list_incidents(db, status, limit)


@router.get("/{incident_id}", response_model=IncidentOut)
def get_incident(
    incident_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> Incident:
    return incident_service.get_incident(db, incident_id)


@router.patch("/{incident_id}", response_model=IncidentOut)
def update_incident(
    incident_id: int,
    payload: IncidentStatusUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_role("ml_engineer")),
) -> Incident:
    return incident_service.update_status(db, incident_id, payload.status, payload.notes)


@router.post("/evaluate")
def evaluate(
    db: Session = Depends(get_db), _: User = Depends(require_role("ml_engineer"))
) -> dict[str, Any]:
    """Run threshold + Isolation Forest checks over stored monitoring windows."""
    created = incident_service.evaluate_operational(db)
    return {"created": len(created), "incidents": [i.id for i in created]}


@router.get("/{incident_id}/narrative")
def narrative(
    incident_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> dict[str, Any]:
    incident = incident_service.get_incident(db, incident_id)
    text = incident_service.llm_narrative(incident)
    return {
        "incident_id": incident_id,
        "narrative": text or incident.summary,
        "source": "llm" if text else "deterministic",
    }
