from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel

from app.schemas.common import ORMModel


class ModelVersionOut(ORMModel):
    id: int
    model_id: int
    version: int
    algorithm: str
    params: Optional[dict[str, Any]] = None
    metrics: Optional[dict[str, Any]] = None
    role: str
    is_current: bool
    mlflow_run_id: Optional[str] = None
    created_at: datetime


class ModelOut(ORMModel):
    id: int
    name: str
    task_type: str
    target_column: str
    description: str
    dataset_id: Optional[int] = None
    created_at: datetime


class ModelDetail(ModelOut):
    versions: list[ModelVersionOut] = []


class ModelVersionDetail(ModelVersionOut):
    feature_names: Optional[list[str]] = None
    schema_info: Optional[dict[str, Any]] = None
    artifact_path: str
    reference_data_path: Optional[str] = None


class ModelCompareRequest(BaseModel):
    version_ids: list[int]
