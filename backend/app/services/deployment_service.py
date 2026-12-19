"""Deployment engine: activation, rollback, prediction serving and logging."""
from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.base import utcnow
from app.ml_engine.artifacts import load_metadata, load_model
from app.models import ApprovalLog, Deployment, ModelVersion, Prediction, User
from app.services import registry_service

logger = get_logger(__name__)

_CACHE: dict[int, dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()


def _load_bundle(version: ModelVersion) -> dict[str, Any]:
    """Load and cache the model pipeline for a version."""
    with _CACHE_LOCK:
        cached = _CACHE.get(version.id)
        if cached is not None:
            return cached
    try:
        pipeline = load_model(version.artifact_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Model artifact for version {version.id} is missing on disk. Re-train or restore the artifact.",
        ) from exc
    bundle = {
        "pipeline": pipeline,
        "metadata": load_metadata(version.artifact_path),
        "schema": version.schema_info or {},
    }
    with _CACHE_LOCK:
        _CACHE[version.id] = bundle
    return bundle


def invalidate_cache(version_id: int | None = None) -> None:
    with _CACHE_LOCK:
        if version_id is None:
            _CACHE.clear()
        else:
            _CACHE.pop(version_id, None)


def active_deployment(db: Session, model_id: int | None = None) -> Deployment | None:
    query = select(Deployment).where(Deployment.status == "active").order_by(Deployment.activated_at.desc())
    for deployment in db.scalars(query):
        if model_id is None:
            return deployment
        if deployment.model_version and deployment.model_version.model_id == model_id:
            return deployment
    return None


def activate(db: Session, version_id: int, user: User, notes: str = "", environment: str = "production") -> Deployment:
    version = registry_service.get_version(db, version_id)
    # Sanity check: the artifact must actually load before we call it deployed.
    _load_bundle(version)

    model_id = version.model_id
    now = utcnow()
    for previous in db.scalars(
        select(Deployment).where(Deployment.status == "active")
    ):
        if previous.model_version and previous.model_version.model_id == model_id:
            previous.status = "rolled_back"
            previous.deactivated_at = now

    deployment = Deployment(
        model_version_id=version.id,
        environment=environment,
        status="active",
        notes=notes or f"Activated version {version.version} ({version.algorithm})",
        activated_by=user.id,
        activated_at=now,
    )
    db.add(deployment)
    registry_service.promote_to_champion(db, version)
    db.add(
        ApprovalLog(
            entity_type="deployment",
            entity_id=version.id,
            action="activate",
            actor_id=user.id,
            actor_email=user.email,
            notes=deployment.notes,
        )
    )
    db.commit()
    db.refresh(deployment)
    logger.info("Deployment %s active for model %s v%s", deployment.id, model_id, version.version)
    return deployment


def rollback(db: Session, deployment_id: int, user: User) -> Deployment:
    target = db.get(Deployment, deployment_id)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Deployment {deployment_id} not found")
    version = target.model_version
    if version is None:
        raise HTTPException(status_code=409, detail="Deployment has no model version attached.")

    previous = db.scalar(
        select(Deployment)
        .where(
            Deployment.status == "rolled_back",
            Deployment.id != target.id,
            Deployment.model_version_id.in_(
                select(ModelVersion.id).where(ModelVersion.model_id == version.model_id)
            ),
        )
        .order_by(Deployment.activated_at.desc())
    )
    if previous is None:
        raise HTTPException(status_code=409, detail="No earlier deployment of this model is available to roll back to.")

    now = utcnow()
    target.status = "rolled_back"
    target.deactivated_at = now
    previous.status = "active"
    previous.activated_at = now
    previous.deactivated_at = None
    db.add(
        ApprovalLog(
            entity_type="deployment",
            entity_id=previous.id,
            action="rollback",
            actor_id=user.id,
            actor_email=user.email,
            notes=f"Rolled back from deployment {target.id}",
        )
    )
    db.commit()
    db.refresh(previous)
    logger.info("Rolled back to deployment %s", previous.id)
    return previous


def resolve_deployment(db: Session, deployment_id: int | None = None, model_version_id: int | None = None) -> Deployment:
    if deployment_id is not None:
        deployment = db.get(Deployment, deployment_id)
        if deployment is None:
            raise HTTPException(status_code=404, detail=f"Deployment {deployment_id} not found")
        if deployment.status != "active":
            raise HTTPException(status_code=409, detail="That deployment is not active.")
        return deployment
    if model_version_id is not None:
        deployment = db.scalar(
            select(Deployment)
            .where(Deployment.model_version_id == model_version_id, Deployment.status == "active")
            .order_by(Deployment.activated_at.desc())
        )
        if deployment is None:
            raise HTTPException(
                status_code=409,
                detail="That model version is not deployed. Activate it before sending predictions.",
            )
        return deployment
    deployment = active_deployment(db)
    if deployment is None:
        raise HTTPException(
            status_code=409,
            detail="No active deployment. Train and activate a model first.",
        )
    return deployment


def predict(db: Session, records: list[dict[str, Any]], deployment: Deployment) -> dict[str, Any]:
    version = deployment.model_version
    if version is None:
        raise HTTPException(status_code=409, detail="Deployment has no model version.")
    if not records:
        raise HTTPException(status_code=422, detail="At least one record is required.")

    bundle = _load_bundle(version)
    pipeline = bundle["pipeline"]
    feature_names: list[str] = list(bundle["metadata"].get("features") or version.feature_names or [])
    if not feature_names:
        raise HTTPException(status_code=409, detail="Model metadata has no feature list; re-register the model.")

    frame = pd.DataFrame([{name: record.get(name) for name in feature_names} for record in records])
    provided = int(frame.notna().sum().sum())
    if provided == 0:
        raise HTTPException(
            status_code=422,
            detail=f"None of the model features were supplied. Expected: {', '.join(feature_names[:15])}",
        )

    started = time.perf_counter()
    error_message: str | None = None
    predictions_payload: list[dict[str, Any]] = []
    try:
        raw = pipeline.predict(frame)
        latency_ms = (time.perf_counter() - started) * 1000
        classes = bundle["metadata"].get("target_classes") or bundle["schema"].get("target_classes") or []
        proba = None
        if hasattr(pipeline, "predict_proba"):
            try:
                proba = pipeline.predict_proba(frame)
            except Exception:
                proba = None

        for index, value in enumerate(raw):
            item: dict[str, Any] = {"prediction": None, "confidence": None, "probabilities": None}
            if classes:
                label = classes[int(value)] if classes and int(value) < len(classes) else str(value)
                item["prediction"] = label
            else:
                item["prediction"] = float(value)
            if proba is not None:
                row = np.asarray(proba[index], dtype=float)
                item["confidence"] = round(float(np.max(row)), 6)
                if classes and len(classes) == len(row):
                    item["probabilities"] = {str(c): round(float(p), 6) for c, p in zip(classes, row)}
            predictions_payload.append(item)
    except Exception as exc:
        latency_ms = (time.perf_counter() - started) * 1000
        error_message = str(exc)
        db.add(
            Prediction(
                deployment_id=deployment.id,
                model_version_id=version.id,
                request_payload={"records": records[:20]},
                prediction=None,
                latency_ms=latency_ms,
                status="error",
                error_message=error_message[:2000],
            )
        )
        db.commit()
        raise HTTPException(status_code=422, detail=f"Prediction failed: {error_message}")

    for record, item in zip(records, predictions_payload):
        value = item["prediction"]
        db.add(
            Prediction(
                deployment_id=deployment.id,
                model_version_id=version.id,
                request_payload=record,
                prediction=item,
                predicted_label=str(value) if isinstance(value, str) else None,
                predicted_value=float(value) if isinstance(value, (int, float)) else None,
                confidence=item["confidence"],
                latency_ms=latency_ms / max(len(records), 1),
                status="success",
            )
        )
    db.commit()

    model_name = version.model.name if version.model else "model"
    return {
        "deployment_id": deployment.id,
        "model_version_id": version.id,
        "model_name": model_name,
        "version": version.version,
        "algorithm": version.algorithm,
        "task_type": version.model.task_type if version.model else "unknown",
        "latency_ms": round(latency_ms, 3),
        "predictions": predictions_payload,
    }


def record_feedback(db: Session, items: list[tuple[int, Any]], task_type: str) -> int:
    """Attach ground-truth labels to past predictions (enables live evaluation)."""
    updated = 0
    for prediction_id, actual in items:
        prediction = db.get(Prediction, prediction_id)
        if prediction is None:
            continue
        if task_type == "classification":
            prediction.actual_label = str(actual)
        else:
            try:
                prediction.actual_value = float(actual)
            except (TypeError, ValueError):
                raise HTTPException(status_code=422, detail=f"Actual value for prediction {prediction_id} must be numeric.")
        prediction.labelled_at = utcnow()
        updated += 1
    db.commit()
    return updated
