from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class MonitoringLogOut(ORMModel):
    id: int
    deployment_id: int
    window_start: datetime
    window_end: datetime
    total_predictions: int
    error_count: int
    error_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    prediction_distribution: Optional[dict[str, Any]] = None
    performance: Optional[dict[str, Any]] = None
    created_at: datetime


class MonitoringOverview(BaseModel):
    totals: dict[str, Any]
    drift: dict[str, Any]
    performance: Optional[dict[str, Any]] = None
    latency: dict[str, Any]
    errors: dict[str, Any] = {}
    active_deployment: Optional[dict[str, Any]] = None
    recent_predictions: list[dict[str, Any]]
    recent_experiments: list[dict[str, Any]]
    attention: list[dict[str, Any]]


class DriftReportOut(ORMModel):
    id: int
    deployment_id: int
    model_version_id: int
    method: str
    sample_size: int
    reference_size: int
    feature_count: int
    drifted_feature_count: int
    drift_share: float
    dataset_drift: bool
    severity: str
    details: Optional[dict[str, Any]] = None
    created_at: datetime


class DriftRunRequest(BaseModel):
    deployment_id: Optional[int] = None
    window_size: int = 500
