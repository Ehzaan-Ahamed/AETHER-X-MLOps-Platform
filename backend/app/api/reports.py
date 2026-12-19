"""Module 9 — reports and analytics."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.schemas.report import ReportDefinition, ReportPreview
from app.services import report_service

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("", response_model=list[ReportDefinition])
def list_reports(_: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    return report_service.list_reports()


@router.get("/{report_id}", response_model=ReportPreview)
def preview_report(
    report_id: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> dict[str, Any]:
    return report_service.preview(db, report_id)


@router.get("/{report_id}/export")
def export_report(
    report_id: str,
    format: str = Query(default="csv", pattern="^(csv|pdf)$"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    content, media_type, filename = report_service.export(db, report_id, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
