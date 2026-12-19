from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class DatasetOut(ORMModel):
    id: int
    name: str
    original_filename: str
    file_size_bytes: int
    n_rows: int
    n_columns: int
    task_type: Optional[str] = None
    target_column: Optional[str] = None
    owner_id: Optional[int] = None
    created_at: datetime


class DatasetDetail(DatasetOut):
    analysis: Optional[dict[str, Any]] = None


class DatasetUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    task_type: Optional[str] = None
    target_column: Optional[str] = None


class DatasetPreview(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
