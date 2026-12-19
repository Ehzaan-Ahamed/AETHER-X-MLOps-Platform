"""Continuous monitoring: aggregates, drift runs, operational metrics."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.base import utcnow
from app.drift_detection.detector import detect_drift
from app.ml_engine.artifacts import load_reference_data
from app.models import (
    Dataset,
    Deployment,
    DriftReport,
    Experiment,
    Incident,
    Model,
    ModelVersion,
    MonitoringLog,
    Prediction,
    RetrainingRun,
)
from app.monitoring.performance import (
    error_stats,
    latency_stats,
    labelled_performance,
    performance_summary,
    prediction_distribution,
)
from app.services import deployment_service, incident_service

logger = get_logger(__name__)


def recent_predictions(db: Session, deployment_id: int | None = None, limit: int = 500) -> list[Prediction]:
    query = select(Prediction).order_by(Prediction.created_at.desc()).limit(limit)
    if deployment_id is not None:
        query = (
            select(Prediction)
            .where(Prediction.deployment_id == deployment_id)
            .order_by(Prediction.created_at.desc())
            .limit(limit)
        )
    return list(db.scalars(query))


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def overview(db: Session) -> dict[str, Any]:
    active = deployment_service.active_deployment(db)
    predictions = recent_predictions(db, limit=1000)
    frame = pd.DataFrame(
        [
            {
                "status": p.status,
                "latency_ms": p.latency_ms,
                "predicted_label": p.predicted_label,
                "predicted_value": p.predicted_value,
                "actual_label": p.actual_label,
                "actual_value": p.actual_value,
            }
            for p in predictions
        ]
    )

    latest_drift = db.scalar(select(DriftReport).order_by(DriftReport.created_at.desc()))
    open_incidents = _count_where(db, Incident, Incident.status != "resolved")
    drift_alerts = _count_where(db, DriftReport, DriftReport.dataset_drift.is_(True))

    totals = {
        "datasets": _count(db, Dataset),
        "experiments": _count(db, Experiment),
        "models": _count(db, Model),
        "model_versions": _count(db, ModelVersion),
        "deployments": _count(db, Deployment),
        "active_deployments": _count_where(db, Deployment, Deployment.status == "active"),
        "predictions": _count(db, Prediction),
        "incidents_open": open_incidents,
        "drift_alerts": drift_alerts,
        "retraining_runs": _count(db, RetrainingRun),
    }

    attention: list[dict[str, Any]] = []
    for incident in db.scalars(
        select(Incident).where(Incident.status != "resolved").order_by(Incident.created_at.desc()).limit(5)
    ):
        attention.append(
            {
                "type": "incident",
                "id": incident.id,
                "title": incident.title,
                "severity": incident.severity,
                "created_at": incident.created_at.isoformat(),
            }
        )
    if latest_drift and latest_drift.dataset_drift:
        attention.append(
            {
                "type": "drift",
                "id": latest_drift.id,
                "title": f"Drift on {latest_drift.drifted_feature_count} feature(s) "
                f"({round(latest_drift.drift_share * 100)}% of features)",
                "severity": latest_drift.severity,
                "created_at": latest_drift.created_at.isoformat(),
            }
        )

    recent_experiments = [
        {
            "id": e.id,
            "name": e.name,
            "status": e.status,
            "progress": e.progress,
            "task_type": e.task_type,
            "primary_metric": e.primary_metric,
            "created_at": e.created_at.isoformat(),
            "best": ((e.results or {}).get("best") or {}).get("algorithm"),
        }
        for e in db.scalars(select(Experiment).order_by(Experiment.created_at.desc()).limit(6))
    ]

    return {
        "totals": totals,
        "drift": {
            "latest": (
                {
                    "id": latest_drift.id,
                    "dataset_drift": latest_drift.dataset_drift,
                    "drift_share": latest_drift.drift_share,
                    "drifted_feature_count": latest_drift.drifted_feature_count,
                    "feature_count": latest_drift.feature_count,
                    "severity": latest_drift.severity,
                    "created_at": latest_drift.created_at.isoformat(),
                }
                if latest_drift
                else None
            ),
            "alerts": drift_alerts,
            "history": [
                {
                    "id": r.id,
                    "drift_share": r.drift_share,
                    "dataset_drift": r.dataset_drift,
                    "severity": r.severity,
                    "created_at": r.created_at.isoformat(),
                }
                for r in db.scalars(select(DriftReport).order_by(DriftReport.created_at.desc()).limit(20))
            ],
        },
        "performance": (
            performance_summary(frame, active.model_version.model.task_type)
            if active and active.model_version and active.model_version.model
            else None
        ),
        "latency": latency_stats(frame),
        "errors": error_stats(frame),
        "active_deployment": (
            {
                "id": active.id,
                "model_version_id": active.model_version_id,
                "model_name": active.model_version.model.name if active.model_version and active.model_version.model else None,
                "version": active.model_version.version if active.model_version else None,
                "algorithm": active.model_version.algorithm if active.model_version else None,
                "activated_at": active.activated_at.isoformat(),
            }
            if active
            else None
        ),
        "recent_predictions": [
            {
                "id": p.id,
                "predicted_label": p.predicted_label,
                "predicted_value": p.predicted_value,
                "confidence": p.confidence,
                "latency_ms": p.latency_ms,
                "status": p.status,
                "created_at": p.created_at.isoformat(),
            }
            for p in predictions[:15]
        ],
        "recent_experiments": recent_experiments,
        "attention": attention,
    }


def _count_where(db: Session, model, condition) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(condition)) or 0)


def metrics_series(db: Session, deployment_id: int | None = None, hours: int = 24) -> dict[str, Any]:
    since = utcnow() - timedelta(hours=hours)
    query = select(Prediction).where(Prediction.created_at >= since).order_by(Prediction.created_at.asc())
    if deployment_id is not None:
        query = query.where(Prediction.deployment_id == deployment_id)
    rows = list(db.scalars(query))
    if not rows:
        return {"buckets": [], "latency": [], "errors": [], "volume": [], "window_hours": hours}

    frame = pd.DataFrame(
        [{"created_at": r.created_at, "latency_ms": r.latency_ms, "status": r.status} for r in rows]
    )
    frame["bucket"] = pd.to_datetime(frame["created_at"]).dt.floor("h")
    grouped = frame.groupby("bucket").agg(
        volume=("status", "size"),
        errors=("status", lambda s: int((s != "success").sum())),
        avg_latency=("latency_ms", "mean"),
        p95_latency=("latency_ms", lambda s: float(pd.Series(s).quantile(0.95))),
    )
    buckets = [str(idx) for idx in grouped.index]
    return {
        "window_hours": hours,
        "buckets": buckets,
        "volume": [int(v) for v in grouped["volume"]],
        "errors": [int(v) for v in grouped["errors"]],
        "latency": [round(float(v), 2) for v in grouped["avg_latency"]],
        "p95_latency": [round(float(v), 2) for v in grouped["p95_latency"]],
    }


def persist_window(db: Session, deployment: Deployment, window_size: int = 500) -> MonitoringLog:
    """Aggregate the latest predictions into a monitoring_logs row."""
    predictions = recent_predictions(db, deployment.id, limit=window_size)
    if not predictions:
        raise HTTPException(status_code=409, detail="No predictions recorded for this deployment yet.")
    frame = pd.DataFrame(
        [
            {
                "status": p.status,
                "latency_ms": p.latency_ms,
                "predicted_label": p.predicted_label,
                "predicted_value": p.predicted_value,
                "actual_label": p.actual_label,
                "actual_value": p.actual_value,
            }
            for p in predictions
        ]
    )
    task_type = deployment.model_version.model.task_type if deployment.model_version and deployment.model_version.model else "classification"
    latency = latency_stats(frame)
    errors = error_stats(frame)
    log = MonitoringLog(
        deployment_id=deployment.id,
        window_start=predictions[-1].created_at,
        window_end=predictions[0].created_at,
        total_predictions=errors["total"],
        error_count=errors["errors"],
        error_rate=errors["error_rate"],
        avg_latency_ms=latency["avg_ms"],
        p95_latency_ms=latency["p95_ms"],
        prediction_distribution=prediction_distribution(frame),
        performance={"labelled": labelled_performance(frame, task_type)},
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def run_drift(db: Session, deployment_id: int | None, window_size: int = 500, user=None) -> DriftReport:
    deployment = deployment_service.resolve_deployment(db, deployment_id=deployment_id)
    version = deployment.model_version
    if version is None:
        raise HTTPException(status_code=409, detail="Deployment has no model version.")

    reference = load_reference_data(version.reference_data_path)
    if reference is None or reference.empty:
        raise HTTPException(
            status_code=409,
            detail="No reference data stored for this model version — re-train to enable drift detection.",
        )

    predictions = recent_predictions(db, deployment.id, limit=window_size)
    rows = [p.request_payload for p in predictions if p.request_payload]
    if len(rows) < 5:
        raise HTTPException(
            status_code=409,
            detail=f"Only {len(rows)} production record(s) available — send at least 5 predictions before running drift detection.",
        )

    current = pd.DataFrame(rows)
    features = version.feature_names or [c for c in reference.columns]
    try:
        result = detect_drift(reference, current, feature_names=features)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    report = DriftReport(
        deployment_id=deployment.id,
        model_version_id=version.id,
        method=result["method"],
        sample_size=result["sample_size"],
        reference_size=result["reference_size"],
        feature_count=result["feature_count"],
        drifted_feature_count=result["drifted_feature_count"],
        drift_share=result["drift_share"],
        dataset_drift=result["dataset_drift"],
        severity=result["severity"],
        details=result,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    persist_window(db, deployment, window_size)

    if result["dataset_drift"] or result["severity"] in {"warning", "critical"}:
        incident_service.create_from_drift(db, report, deployment)

    return report


def list_drift_reports(db: Session, limit: int = 50) -> list[DriftReport]:
    return list(db.scalars(select(DriftReport).order_by(DriftReport.created_at.desc()).limit(limit)))
