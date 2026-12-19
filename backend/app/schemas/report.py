from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ReportDefinition(BaseModel):
    id: str
    title: str
    description: str
    formats: list[str]


class ReportPreview(BaseModel):
    id: str
    title: str
    generated_at: str
    row_count: int = 0
    sections: list[dict[str, Any]]
