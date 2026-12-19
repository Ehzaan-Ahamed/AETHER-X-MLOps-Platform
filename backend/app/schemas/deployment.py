from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class DeploymentCreate(BaseModel):
    model_version_id: int
    environment: str = "production"
    notes: str = ""


class DeploymentOut(ORMModel):
    id: int
    model_version_id: int
    environment: str
    status: str
    notes: str
    activated_by: Optional[int] = None
    activated_at: datetime
    deactivated_at: Optional[datetime] = None


class DeploymentStatus(BaseModel):
    active: bool
    deployment: Optional[DeploymentOut] = None
    model_name: Optional[str] = None
    version: Optional[int] = None
    algorithm: Optional[str] = None


class PredictRequest(BaseModel):
    records: list[dict[str, Any]] = Field(min_length=1)
    deployment_id: Optional[int] = None
    model_version_id: Optional[int] = None


class PredictItem(BaseModel):
    prediction: Any
    confidence: Optional[float] = None
    probabilities: Optional[dict[str, float]] = None


class PredictResponse(BaseModel):
    deployment_id: int
    model_version_id: int
    model_name: str
    version: int
    algorithm: str
    task_type: str
    latency_ms: float
    predictions: list[PredictItem]


class FeedbackItem(BaseModel):
    prediction_id: int
    actual: Any


class FeedbackRequest(BaseModel):
    items: list[FeedbackItem] = Field(min_length=1)
