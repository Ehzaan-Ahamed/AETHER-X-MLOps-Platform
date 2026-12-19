from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel

CLASSIFICATION_METRICS = {"accuracy", "precision", "recall", "f1", "roc_auc"}
REGRESSION_METRICS = {"mae", "mse", "rmse", "r2"}
CLASSIFICATION_ALGORITHMS = {"logistic_regression", "decision_tree", "random_forest", "svm", "xgboost"}
REGRESSION_ALGORITHMS = {"linear_regression", "decision_tree", "random_forest", "xgboost"}


class TrainingStartRequest(BaseModel):
    dataset_id: int
    task_type: str
    target_column: str
    algorithms: Optional[list[str]] = None
    primary_metric: Optional[str] = None
    test_size: float = Field(default=0.2, gt=0.05, lt=0.6)
    tune: bool = True
    optuna_trials: int = Field(default=5, ge=0, le=60)
    model_name: Optional[str] = None
    experiment_name: Optional[str] = None

    @field_validator("task_type")
    @classmethod
    def _task_ok(cls, value: str) -> str:
        if value not in {"classification", "regression"}:
            raise ValueError("task_type must be 'classification' or 'regression'")
        return value


class ExperimentOut(ORMModel):
    id: int
    name: str
    dataset_id: int
    task_type: str
    target_column: str
    primary_metric: str
    status: str
    progress: int
    stage_message: str
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime


class ExperimentResults(BaseModel):
    experiment: ExperimentOut
    results: Optional[dict[str, Any]] = None
