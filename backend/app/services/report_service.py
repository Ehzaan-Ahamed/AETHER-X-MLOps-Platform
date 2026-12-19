"""Reports & analytics: JSON preview, CSV and PDF export."""
from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.database.base import utcnow
from app.models import (
    ApprovalLog,
    Dataset,
    Deployment,
    DriftReport,
    Experiment,
    Incident,
    Model,
    ModelVersion,
    Prediction,
    RetrainingRun,
)

logger = get_logger(__name__)

REPORTS: list[dict[str, Any]] = [
    {"id": "platform_overview", "title": "Platform Overview", "description": "Inventory of datasets, models, deployments and predictions.", "formats": ["csv", "pdf"]},
    {"id": "dataset_analysis", "title": "Dataset Analysis", "description": "Profiling of every uploaded dataset: shape, quality, missing values.", "formats": ["csv", "pdf"]},
    {"id": "training_results", "title": "Training Results", "description": "Every experiment with its candidate algorithms and metrics.", "formats": ["csv", "pdf"]},
    {"id": "model_registry", "title": "Model Registry & Version History", "description": "Registered models with all versions, metrics and roles.", "formats": ["csv", "pdf"]},
    {"id": "deployment_history", "title": "Deployment History", "description": "Every activation and rollback with timestamps.", "formats": ["csv", "pdf"]},
    {"id": "drift_reports", "title": "Drift Reports", "description": "Statistical drift results with affected features.", "formats": ["csv", "pdf"]},
    {"id": "monitoring_history", "title": "Monitoring History", "description": "Prediction volume, latency and error trends.", "formats": ["csv", "pdf"]},
    {"id": "incidents", "title": "Incident Reports", "description": "Detected incidents, evidence and recommendations.", "formats": ["csv", "pdf"]},
    {"id": "retraining_history", "title": "Retraining & Approval History", "description": "Retraining runs, challenger comparisons and approvals.", "formats": ["csv", "pdf"]},
]


def list_reports() -> list[dict[str, Any]]:
    return REPORTS


def _definition(report_id: str) -> dict[str, Any]:
    for report in REPORTS:
        if report["id"] == report_id:
            return report
    raise HTTPException(status_code=404, detail=f"Unknown report '{report_id}'")


def build_rows(db: Session, report_id: str) -> list[dict[str, Any]]:
    """Return flat rows for a report (also used as the CSV body)."""
    if report_id == "platform_overview":
        return [
            {"metric": "datasets", "value": db.query(Dataset).count()},
            {"metric": "experiments", "value": db.query(Experiment).count()},
            {"metric": "models", "value": db.query(Model).count()},
            {"metric": "model_versions", "value": db.query(ModelVersion).count()},
            {"metric": "deployments", "value": db.query(Deployment).count()},
            {"metric": "predictions", "value": db.query(Prediction).count()},
            {"metric": "drift_reports", "value": db.query(DriftReport).count()},
            {"metric": "incidents", "value": db.query(Incident).count()},
            {"metric": "retraining_runs", "value": db.query(RetrainingRun).count()},
        ]

    if report_id == "dataset_analysis":
        rows = []
        for dataset in db.scalars(select(Dataset).order_by(Dataset.created_at.desc())):
            analysis = dataset.analysis or {}
            rows.append(
                {
                    "id": dataset.id,
                    "name": dataset.name,
                    "rows": dataset.n_rows,
                    "columns": dataset.n_columns,
                    "quality_score": (analysis.get("quality") or {}).get("score"),
                    "missing_total": analysis.get("missing_total"),
                    "duplicate_rows": analysis.get("duplicate_rows"),
                    "task_type": dataset.task_type,
                    "target_column": dataset.target_column,
                    "created_at": dataset.created_at.isoformat(),
                }
            )
        return rows

    if report_id == "training_results":
        rows = []
        for experiment in db.scalars(select(Experiment).order_by(Experiment.created_at.desc())):
            best = ((experiment.results or {}).get("best") or {})
            metrics = best.get("metrics") or {}
            rows.append(
                {
                    "experiment_id": experiment.id,
                    "name": experiment.name,
                    "dataset_id": experiment.dataset_id,
                    "task_type": experiment.task_type,
                    "primary_metric": experiment.primary_metric,
                    "status": experiment.status,
                    "best_algorithm": best.get("algorithm"),
                    "best_score": best.get("primary_value"),
                    "accuracy": metrics.get("accuracy"),
                    "f1": metrics.get("f1"),
                    "rmse": metrics.get("rmse"),
                    "r2": metrics.get("r2"),
                    "created_at": experiment.created_at.isoformat(),
                }
            )
        return rows

    if report_id == "model_registry":
        rows = []
        for model in db.scalars(select(Model).order_by(Model.created_at.desc())):
            for version in model.versions:
                metrics = version.metrics or {}
                rows.append(
                    {
                        "model_id": model.id,
                        "model": model.name,
                        "version": version.version,
                        "algorithm": version.algorithm,
                        "role": version.role,
                        "primary_metric_value": metrics.get("f1") if model.task_type == "classification" else metrics.get("rmse"),
                        "accuracy": metrics.get("accuracy"),
                        "r2": metrics.get("r2"),
                        "mlflow_run_id": version.mlflow_run_id,
                        "created_at": version.created_at.isoformat(),
                    }
                )
        return rows

    if report_id == "deployment_history":
        rows = []
        for deployment in db.scalars(select(Deployment).order_by(Deployment.activated_at.desc())):
            version = deployment.model_version
            rows.append(
                {
                    "deployment_id": deployment.id,
                    "model": version.model.name if version and version.model else None,
                    "version": version.version if version else None,
                    "algorithm": version.algorithm if version else None,
                    "environment": deployment.environment,
                    "status": deployment.status,
                    "activated_at": deployment.activated_at.isoformat(),
                    "deactivated_at": deployment.deactivated_at.isoformat() if deployment.deactivated_at else None,
                    "notes": deployment.notes,
                }
            )
        return rows

    if report_id == "drift_reports":
        rows = []
        for report in db.scalars(select(DriftReport).order_by(DriftReport.created_at.desc())):
            rows.append(
                {
                    "id": report.id,
                    "deployment_id": report.deployment_id,
                    "model_version_id": report.model_version_id,
                    "method": report.method,
                    "sample_size": report.sample_size,
                    "feature_count": report.feature_count,
                    "drifted_feature_count": report.drifted_feature_count,
                    "drift_share": report.drift_share,
                    "dataset_drift": report.dataset_drift,
                    "severity": report.severity,
                    "drifted_features": ", ".join((report.details or {}).get("drifted_features", [])),
                    "created_at": report.created_at.isoformat(),
                }
            )
        return rows

    if report_id == "monitoring_history":
        from app.models import MonitoringLog

        rows = []
        for log in db.scalars(select(MonitoringLog).order_by(MonitoringLog.created_at.desc()).limit(500)):
            rows.append(
                {
                    "id": log.id,
                    "deployment_id": log.deployment_id,
                    "window_start": log.window_start.isoformat(),
                    "window_end": log.window_end.isoformat(),
                    "total_predictions": log.total_predictions,
                    "error_count": log.error_count,
                    "error_rate": log.error_rate,
                    "avg_latency_ms": log.avg_latency_ms,
                    "p95_latency_ms": log.p95_latency_ms,
                }
            )
        return rows

    if report_id == "incidents":
        rows = []
        for incident in db.scalars(select(Incident).order_by(Incident.created_at.desc())):
            rows.append(
                {
                    "id": incident.id,
                    "title": incident.title,
                    "category": incident.category,
                    "severity": incident.severity,
                    "status": incident.status,
                    "detected_by": incident.detected_by,
                    "summary": incident.summary,
                    "recommendation": incident.recommendation,
                    "created_at": incident.created_at.isoformat(),
                    "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
                }
            )
        return rows

    if report_id == "retraining_history":
        rows = []
        for run in db.scalars(select(RetrainingRun).order_by(RetrainingRun.created_at.desc())):
            rows.append(
                {
                    "id": run.id,
                    "model_id": run.model_id,
                    "base_version_id": run.base_version_id,
                    "challenger_version_id": run.challenger_version_id,
                    "trigger": run.trigger,
                    "status": run.status,
                    "passed_acceptance": run.passed_acceptance,
                    "primary_gain": (run.comparison or {}).get("primary_gain"),
                    "decided_by": run.decided_by,
                    "decision_notes": run.decision_notes,
                    "created_at": run.created_at.isoformat(),
                }
            )
        return rows

    raise HTTPException(status_code=404, detail=f"Unknown report '{report_id}'")


def to_csv(rows: list[dict[str, Any]]) -> bytes:
    if not rows:
        return b"no data\n"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue().encode("utf-8")


def to_pdf(report_id: str, rows: list[dict[str, Any]]) -> bytes:
    definition = _definition(report_id)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=definition["title"],
        author="AETHER-X",
    )
    styles = getSampleStyleSheet()
    heading = ParagraphStyle("AetherHeading", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#1b2559"))
    sub = ParagraphStyle("AetherSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#555f7c"))

    story: list[Any] = [
        Paragraph("AETHER-X", heading),
        Paragraph(definition["title"], styles["Heading2"]),
        Paragraph(definition["description"], sub),
        Paragraph(f"Generated: {datetime.now().strftime('%d %b %Y, %H:%M')}", sub),
        Spacer(1, 8 * mm),
    ]

    if not rows:
        story.append(Paragraph("No data available yet for this report.", styles["Normal"]))
    else:
        headers = list(rows[0].keys())[:7]
        table_data = [headers] + [[_short(row.get(h)) for h in headers] for row in rows[:120]]
        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1b2559")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c8cfe3")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f4fb")]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(table)
        if len(rows) > 120:
            story.append(Spacer(1, 4 * mm))
            story.append(Paragraph(f"Showing 120 of {len(rows)} rows. Export CSV for the full dataset.", sub))

    doc.build(story)
    return buffer.getvalue()


def _short(value: Any, limit: int = 42) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def export(db: Session, report_id: str, fmt: str) -> tuple[bytes, str, str]:
    definition = _definition(report_id)
    rows = build_rows(db, report_id)
    stamp = utcnow().strftime("%Y%m%d_%H%M%S")
    if fmt == "csv":
        return to_csv(rows), "text/csv", f"{report_id}_{stamp}.csv"
    if fmt == "pdf":
        return to_pdf(report_id, rows), "application/pdf", f"{report_id}_{stamp}.pdf"
    raise HTTPException(status_code=400, detail="format must be 'csv' or 'pdf'")


def preview(db: Session, report_id: str) -> dict[str, Any]:
    definition = _definition(report_id)
    rows = build_rows(db, report_id)
    return {
        "id": report_id,
        "title": definition["title"],
        "generated_at": utcnow().isoformat(),
        "row_count": len(rows),
        "sections": [{"name": definition["title"], "columns": list(rows[0].keys()) if rows else [], "rows": rows[:50]}],
    }
