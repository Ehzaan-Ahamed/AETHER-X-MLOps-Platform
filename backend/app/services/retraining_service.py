"""Intelligent retraining: recommendation -> challenger -> comparison -> approval.

The production model is NEVER replaced automatically. A human must approve.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

import pandas as pd

from app.core.config import settings
from app.core.logging import get_logger
from app.database.base import utcnow
from app.database.session import SessionLocal
from app.ml_engine.trainer import compare_versions, run_training
from app.models import (
    ApprovalLog,
    Dataset,
    Experiment,
    Incident,
    Model,
    ModelVersion,
    RetrainingRun,
    User,
)
from app.services import dataset_service, deployment_service, registry_service

logger = get_logger(__name__)


def recommend(
    db: Session,
    model_id: int,
    user: User,
    incident_id: int | None = None,
    dataset_id: int | None = None,
    reason: str = "",
) -> RetrainingRun:
    model = registry_service.get_model(db, model_id)
    champion = registry_service.champion_version(db, model.id)
    if champion is None:
        latest = db.scalar(
            select(ModelVersion).where(ModelVersion.model_id == model.id).order_by(ModelVersion.version.desc())
        )
        champion = latest
    if champion is None:
        raise HTTPException(status_code=409, detail="This model has no registered version to retrain from.")

    if incident_id is not None:
        incident = db.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    run = RetrainingRun(
        model_id=model.id,
        base_version_id=champion.id,
        incident_id=incident_id,
        dataset_id=dataset_id or model.dataset_id,
        trigger="incident" if incident_id else "manual",
        status="recommended",
        comparison={"reason": reason or "Retraining recommended after monitoring review."},
        requested_by=user.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    logger.info("Retraining recommendation %s created for model %s", run.id, model.id)
    return run


def start(db: Session, retraining_id: int, user: User, dataset_id: int | None = None,
          algorithms: list[str] | None = None, tune: bool = True, optuna_trials: int = 5) -> RetrainingRun:
    run = get_run(db, retraining_id)
    if run.status not in {"recommended", "queued", "failed", "rejected"}:
        raise HTTPException(status_code=409, detail=f"Retraining run is '{run.status}' and cannot be started again.")

    model = registry_service.get_model(db, run.model_id)
    base_version = registry_service.get_version(db, run.base_version_id) if run.base_version_id else None
    if base_version is None:
        raise HTTPException(status_code=409, detail="Base model version is missing.")

    target_dataset_id = dataset_id or run.dataset_id or model.dataset_id
    if target_dataset_id is None:
        raise HTTPException(status_code=409, detail="No dataset available for retraining.")

    dataset = dataset_service.get_dataset(db, target_dataset_id)
    frame = dataset_service.dataset_frame(dataset)
    if model.target_column not in frame.columns:
        raise HTTPException(
            status_code=409,
            detail=f"Dataset '{dataset.name}' has no target column '{model.target_column}'. Upload labelled data first.",
        )

    # Standard MLOps practice: retrain on the original training data PLUS the
    # newly labelled production data, never on the new data alone.
    base_dataset = db.get(Dataset, model.dataset_id) if model.dataset_id else None
    combined_note = ""
    if base_dataset is not None and base_dataset.id != dataset.id:
        try:
            base_frame = dataset_service.dataset_frame(base_dataset)
        except HTTPException:
            base_frame = None
        if base_frame is not None and model.target_column in base_frame.columns:
            shared = [c for c in base_frame.columns if c in frame.columns]
            frame = pd.concat([base_frame[shared], frame[shared]], ignore_index=True)
            combined_note = f"{len(base_frame)} original + {len(frame) - len(base_frame)} new labelled rows"

    run.status = "running"
    run.dataset_id = target_dataset_id
    run.error_message = None
    db.commit()

    try:
        outcome = run_training(
            df=frame,
            task_type=model.task_type,
            target_column=model.target_column,
            algorithms=algorithms or [base_version.algorithm],
            primary_metric=(base_version.metrics or {}).get("primary_metric") or None,
            tune=tune,
            optuna_trials=optuna_trials,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Retraining %s failed", retraining_id)
        run.status = "failed"
        run.error_message = str(exc)[:2000]
        db.commit()
        return run

    experiment = Experiment(
        name=f"Retraining · {model.name} v{base_version.version + 1}"
        + (f" ({combined_note})" if combined_note else ""),
        dataset_id=dataset.id,
        task_type=model.task_type,
        target_column=model.target_column,
        primary_metric=outcome.results["primary_metric"],
        algorithms=outcome.results["ranking"],
        status="completed",
        progress=100,
        stage_message="challenger trained",
        created_by=user.id,
        started_at=utcnow(),
        finished_at=utcnow(),
        results=outcome.results,
    )
    db.add(experiment)
    db.commit()
    db.refresh(experiment)

    challenger = registry_service.register_from_outcome(
        db, experiment, outcome, model.name, user=user, role="challenger"
    )

    metric = outcome.results["primary_metric"]
    comparison = compare_versions(
        {"metrics": {**base_version.metrics, "primary_metric": metric}},
        {"metrics": {**challenger.metrics, "primary_metric": metric}},
        metric,
    )

    tolerance = settings.RETRAIN_GUARDRAIL_TOLERANCE
    acceptance = {
        "primary_metric": metric,
        "minimum_improvement": settings.RETRAIN_MIN_IMPROVEMENT,
        "guardrail_tolerance": tolerance,
        "primary_gain": comparison["primary_gain"],
        "challenger_better": comparison["challenger_better"],
        "criteria": [
            f"{metric} must improve by at least {settings.RETRAIN_MIN_IMPROVEMENT}",
            f"guardrail metrics (precision, recall, f1, r2) may not drop by more than {tolerance}",
            "the champion stays in production until a human approves the challenger",
        ],
        "checks": _acceptance_checks(comparison, metric, tolerance),
    }
    passed = all(check["passed"] for check in acceptance["checks"])

    run.challenger_version_id = challenger.id
    run.comparison = comparison
    run.acceptance = acceptance
    run.passed_acceptance = passed
    run.status = "pending_approval" if passed else "completed"
    run.decision_notes = (
        "Challenger meets the acceptance criteria — awaiting human approval."
        if passed
        else "Challenger did not meet the acceptance criteria; production model stays unchanged."
    )
    db.commit()
    db.refresh(run)
    logger.info("Retraining %s produced challenger version %s (passed=%s)", run.id, challenger.id, passed)
    return run


def _acceptance_checks(
    comparison: dict[str, Any], metric: str, tolerance: float
) -> list[dict[str, Any]]:
    """Primary metric must improve; guardrail metrics may not fall past tolerance."""
    checks: list[dict[str, Any]] = [
        {
            "name": f"{metric} improvement >= {settings.RETRAIN_MIN_IMPROVEMENT}",
            "passed": bool(comparison["primary_gain"] >= settings.RETRAIN_MIN_IMPROVEMENT),
            "value": comparison["primary_gain"],
        }
    ]
    for key in ("precision", "recall", "f1", "r2"):
        if key in comparison["delta"] and key != metric:
            checks.append(
                {
                    "name": f"{key} drop <= {tolerance}",
                    "passed": bool(comparison["delta"][key] >= -tolerance),
                    "value": comparison["delta"][key],
                }
            )
    return checks


def decide(db: Session, retraining_id: int, approve: bool, user: User, notes: str = "") -> RetrainingRun:
    run = get_run(db, retraining_id)
    if run.status not in {"pending_approval", "completed"}:
        raise HTTPException(
            status_code=409,
            detail=f"Retraining run is '{run.status}'; only runs awaiting approval can be decided.",
        )
    if approve and run.status != "pending_approval":
        raise HTTPException(status_code=409, detail="Challenger did not pass acceptance criteria and cannot be approved.")

    run.decided_by = user.id
    run.decided_at = utcnow()
    run.decision_notes = notes or ("Approved by reviewer." if approve else "Rejected by reviewer.")

    if approve and run.challenger_version_id:
        deployment = deployment_service.activate(
            db,
            run.challenger_version_id,
            user,
            notes=f"Approved retraining run #{run.id}. {notes}".strip(),
        )
        run.status = "deployed"
        db.add(
            ApprovalLog(
                entity_type="retraining",
                entity_id=run.id,
                action="approve",
                actor_id=user.id,
                actor_email=user.email,
                notes=f"Deployed deployment #{deployment.id}",
            )
        )
    else:
        run.status = "rejected"
        db.add(
            ApprovalLog(
                entity_type="retraining",
                entity_id=run.id,
                action="reject",
                actor_id=user.id,
                actor_email=user.email,
                notes=notes,
            )
        )
    db.commit()
    db.refresh(run)
    logger.info("Retraining %s %s by %s", run.id, "approved" if approve else "rejected", user.email)
    return run


def get_run(db: Session, retraining_id: int) -> RetrainingRun:
    run = db.get(RetrainingRun, retraining_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Retraining run {retraining_id} not found")
    return run


def history(db: Session, model_id: int | None = None, limit: int = 50) -> list[RetrainingRun]:
    query = select(RetrainingRun).order_by(RetrainingRun.created_at.desc()).limit(limit)
    if model_id is not None:
        query = (
            select(RetrainingRun)
            .where(RetrainingRun.model_id == model_id)
            .order_by(RetrainingRun.created_at.desc())
            .limit(limit)
        )
    return list(db.scalars(query))


def run_retraining_job(
    retraining_id: int,
    user_id: int,
    dataset_id: int | None = None,
    algorithms: list[str] | None = None,
    tune: bool = True,
    optuna_trials: int = 5,
) -> None:
    """Background worker entry point (own database session)."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            logger.error("Retraining %s aborted: user %s no longer exists", retraining_id, user_id)
            return
        try:
            start(
                db,
                retraining_id,
                user,
                dataset_id=dataset_id,
                algorithms=algorithms,
                tune=tune,
                optuna_trials=optuna_trials,
            )
        except HTTPException as exc:
            run = db.get(RetrainingRun, retraining_id)
            if run is not None:
                run.status = "failed"
                run.error_message = str(exc.detail)[:2000]
                db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.exception("Retraining job %s crashed", retraining_id)
            run = db.get(RetrainingRun, retraining_id)
            if run is not None:
                run.status = "failed"
                run.error_message = str(exc)[:2000]
                db.commit()
