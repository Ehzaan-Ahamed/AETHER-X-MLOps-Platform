"""Intelligent incident investigation.

Rules + statistical thresholds + Isolation Forest over operational metrics.
An LLM is used only to *phrase* evidence that already exists — never to invent
a cause. Without an API key the deterministic narrative is used.
"""
from __future__ import annotations

from typing import Any

import numpy as np
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.database.base import utcnow
from app.models import Deployment, DriftReport, Incident, MonitoringLog, Prediction

logger = get_logger(__name__)

LATENCY_P95_WARNING_MS = 250.0
LATENCY_P95_CRITICAL_MS = 800.0
ERROR_RATE_WARNING = 0.05
ERROR_RATE_CRITICAL = 0.20


def create_from_drift(db: Session, report: DriftReport, deployment: Deployment) -> Incident:
    details = report.details or {}
    drifted = details.get("drifted_features", [])
    version = deployment.model_version
    model_label = f"{version.model.name} v{version.version}" if version and version.model else f"version {report.model_version_id}"

    severity = "critical" if report.severity == "critical" else "warning"
    feature_list = ", ".join(drifted[:6]) if drifted else "none"
    summary = (
        f"Statistical drift was detected on {report.drifted_feature_count} of {report.feature_count} "
        f"monitored feature(s) ({round(report.drift_share * 100, 1)}% of features) for {model_label}. "
        f"Drifted features: {feature_list}."
    )
    recommendation = (
        "Investigate the drifted features, verify upstream data quality, and evaluate recent labelled "
        "predictions. If live performance has degraded, start a controlled retraining run. "
        "Drift alone does not prove the model is less accurate."
    )
    incident = Incident(
        deployment_id=deployment.id,
        drift_report_id=report.id,
        title=f"Data drift detected — {model_label}",
        category="data_drift",
        severity=severity,
        status="open",
        summary=summary,
        evidence={
            "drift_report_id": report.id,
            "drift_share": report.drift_share,
            "drifted_features": drifted,
            "method": report.method,
            "sample_size": report.sample_size,
            "thresholds": details.get("thresholds"),
            "feature_details": [
                {k: v for k, v in f.items() if k in {"feature", "kind", "method", "statistic", "p_value", "psi", "reason"}}
                for f in (details.get("features") or [])[:20]
            ],
        },
        recommendation=recommendation,
        detected_by="rules+statistics",
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)
    logger.warning("Incident %s opened (data drift)", incident.id)
    return incident


def evaluate_operational(db: Session, deployment_id: int | None = None) -> list[Incident]:
    """Threshold + Isolation Forest checks over recent operational metrics."""
    created: list[Incident] = []
    logs = list(
        db.scalars(
            select(MonitoringLog).order_by(MonitoringLog.created_at.desc()).limit(50)
        )
    )
    if not logs:
        return created

    matrix = np.array([[l.total_predictions, l.error_rate, l.avg_latency_ms, l.p95_latency_ms] for l in logs], dtype=float)
    outlier_flags = np.zeros(len(logs), dtype=bool)
    if len(logs) >= 8:
        try:
            from sklearn.ensemble import IsolationForest

            model = IsolationForest(random_state=settings.DEFAULT_SEED, contamination=0.15)
            outlier_flags = model.fit_predict(matrix) == -1
        except Exception as exc:  # pragma: no cover
            logger.warning("Isolation Forest unavailable: %s", exc)

    latest = logs[0]
    existing_open = db.scalar(
        select(Incident).where(
            Incident.deployment_id == latest.deployment_id,
            Incident.category == "latency",
            Incident.status != "resolved",
        )
    )
    if latest.p95_latency_ms >= LATENCY_P95_WARNING_MS and existing_open is None:
        severity = "critical" if latest.p95_latency_ms >= LATENCY_P95_CRITICAL_MS else "warning"
        incident = Incident(
            deployment_id=latest.deployment_id,
            title=f"Response latency elevated — p95 {round(latest.p95_latency_ms, 1)} ms",
            category="latency",
            severity=severity,
            summary=(
                f"p95 latency over the last window is {round(latest.p95_latency_ms, 1)} ms "
                f"(warning threshold {LATENCY_P95_WARNING_MS:.0f} ms, critical {LATENCY_P95_CRITICAL_MS:.0f} ms) "
                f"across {latest.total_predictions} request(s)."
            ),
            evidence={"p95_latency_ms": latest.p95_latency_ms, "avg_latency_ms": latest.avg_latency_ms, "window": latest.window_end.isoformat()},
            recommendation="Check payload size, feature count and host resources; profile the preprocessing pipeline.",
            detected_by="thresholds",
        )
        db.add(incident)
        created.append(incident)

    existing_errors = db.scalar(
        select(Incident).where(
            Incident.deployment_id == latest.deployment_id,
            Incident.category == "errors",
            Incident.status != "resolved",
        )
    )
    if latest.error_rate >= ERROR_RATE_WARNING and existing_errors is None:
        severity = "critical" if latest.error_rate >= ERROR_RATE_CRITICAL else "warning"
        incident = Incident(
            deployment_id=latest.deployment_id,
            title=f"Prediction failures at {round(latest.error_rate * 100, 1)}%",
            category="errors",
            severity=severity,
            summary=(
                f"{latest.error_count} of {latest.total_predictions} prediction requests failed in the last window."
            ),
            evidence={"error_count": latest.error_count, "error_rate": latest.error_rate},
            recommendation="Inspect failed request payloads for schema mismatches and fix the client contract.",
            detected_by="thresholds",
        )
        db.add(incident)
        created.append(incident)

    if outlier_flags.any() and outlier_flags[0]:
        incident = Incident(
            deployment_id=latest.deployment_id,
            title="Anomalous monitoring window detected",
            category="prediction_anomaly",
            severity="info",
            summary=(
                "The latest monitoring window was flagged as an outlier by Isolation Forest when compared with "
                "recent windows (volume, error rate and latency jointly)."
            ),
            evidence={
                "window": latest.window_end.isoformat(),
                "total_predictions": latest.total_predictions,
                "error_rate": latest.error_rate,
                "p95_latency_ms": latest.p95_latency_ms,
                "windows_compared": len(logs),
            },
            recommendation="Compare this window with the previous ones before acting; isolated outliers are often benign.",
            detected_by="isolation_forest",
        )
        db.add(incident)
        created.append(incident)

    if created:
        db.commit()
        for incident in created:
            db.refresh(incident)
    return created


def llm_narrative(incident: Incident) -> str | None:
    """Optional LLM phrasing of existing evidence. Disabled without an API key."""
    if not settings.LLM_API_KEY or not settings.LLM_BASE_URL or not settings.LLM_MODEL:
        return None
    try:  # pragma: no cover - requires an external API
        import httpx

        prompt = (
            "You are an MLOps assistant. Explain the following incident using ONLY the evidence provided. "
            "Do not invent causes.\n\n"
            f"Title: {incident.title}\nCategory: {incident.category}\nSeverity: {incident.severity}\n"
            f"Evidence: {incident.evidence}\nRecommendation: {incident.recommendation}"
        )
        response = httpx.post(
            f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
            json={"model": settings.LLM_MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0.2},
            timeout=20.0,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except Exception as exc:  # pragma: no cover
        logger.warning("LLM narrative unavailable: %s", exc)
        return None


def list_incidents(db: Session, status: str | None = None, limit: int = 100) -> list[Incident]:
    query = select(Incident).order_by(Incident.created_at.desc()).limit(limit)
    if status:
        query = select(Incident).where(Incident.status == status).order_by(Incident.created_at.desc()).limit(limit)
    return list(db.scalars(query))


def get_incident(db: Session, incident_id: int) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return incident


def update_status(db: Session, incident_id: int, status: str, notes: str = "") -> Incident:
    if status not in {"open", "investigating", "resolved"}:
        raise HTTPException(status_code=422, detail="status must be open, investigating or resolved")
    incident = get_incident(db, incident_id)
    incident.status = status
    if notes:
        incident.recommendation = (incident.recommendation + f"\n\nUpdate: {notes}").strip()
    if status == "resolved":
        incident.resolved_at = utcnow()
    db.commit()
    db.refresh(incident)
    return incident
