from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class IncidentOut(ORMModel):
    id: int
    deployment_id: Optional[int] = None
    drift_report_id: Optional[int] = None
    title: str
    category: str
    severity: str
    status: str
    summary: str
    evidence: Optional[dict[str, Any]] = None
    recommendation: str
    detected_by: str
    created_at: datetime
    resolved_at: Optional[datetime] = None


class IncidentStatusUpdate(BaseModel):
    status: str
    notes: str = ""
