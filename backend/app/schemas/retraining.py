from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class RetrainingRecommendRequest(BaseModel):
    model_id: int
    incident_id: Optional[int] = None
    dataset_id: Optional[int] = None
    reason: str = ""


class RetrainingStartRequest(BaseModel):
    retraining_id: int
    dataset_id: Optional[int] = None
    algorithms: Optional[list[str]] = None
    tune: bool = True
    optuna_trials: int = 5


class RetrainingDecisionRequest(BaseModel):
    approve: bool
    notes: str = ""


class RetrainingOut(ORMModel):
    id: int
    model_id: int
    base_version_id: Optional[int] = None
    challenger_version_id: Optional[int] = None
    incident_id: Optional[int] = None
    dataset_id: Optional[int] = None
    trigger: str
    status: str
    comparison: Optional[dict[str, Any]] = None
    acceptance: Optional[dict[str, Any]] = None
    passed_acceptance: Optional[bool] = None
    error_message: Optional[str] = None
    requested_by: Optional[int] = None
    decided_by: Optional[int] = None
    decision_notes: str
    created_at: datetime
    decided_at: Optional[datetime] = None
