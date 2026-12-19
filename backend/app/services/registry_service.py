"""Model registry: registration, versioning, champion/challenger bookkeeping."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.ml_engine.artifacts import save_model_bundle
from app.ml_engine.trainer import TrainingOutcome
from app.models import Experiment, Model, ModelVersion, User
from app.registry.tracking import log_run

logger = get_logger(__name__)


def _resolve_model(db: Session, experiment: Experiment, model_name: str, user: User | None) -> Model:
    model = db.scalar(select(Model).where(Model.name == model_name))
    if model is not None:
        return model
    model = Model(
        name=model_name,
        task_type=experiment.task_type,
        target_column=experiment.target_column,
        dataset_id=experiment.dataset_id,
        description=f"Registered from experiment #{experiment.id}",
        created_by=user.id if user else None,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return model


def next_version_number(db: Session, model_id: int) -> int:
    current = db.scalar(select(func.max(ModelVersion.version)).where(ModelVersion.model_id == model_id))
    return int(current or 0) + 1


def register_from_outcome(
    db: Session,
    experiment: Experiment,
    outcome: TrainingOutcome,
    model_name: str,
    user: User | None = None,
    role: str = "challenger",
    mlflow_experiment: str = "AETHER-X",
) -> ModelVersion:
    """Persist the winning pipeline and create a new model version."""
    model = _resolve_model(db, experiment, model_name, user)
    version = next_version_number(db, model.id)

    bundle = save_model_bundle(
        model_id=model.id,
        version=version,
        pipeline=outcome.best_pipeline,
        schema_info=outcome.schema_info,
        reference_df=outcome.reference_df if outcome.reference_df is not None else outcome.X_test,
        metadata={
            "model_name": model.name,
            "version": version,
            "algorithm": outcome.best_algorithm,
            "task_type": experiment.task_type,
            "target_column": experiment.target_column,
            "metrics": outcome.results["best"]["metrics"],
            "params": outcome.best_params,
            "features": outcome.results["features"],
            "target_classes": outcome.schema_info.get("target_classes", []),
            "experiment_id": experiment.id,
        },
    )

    run_id = log_run(
        experiment_name=mlflow_experiment,
        run_name=f"{model.name}-v{version}",
        params={"algorithm": outcome.best_algorithm, **{k: str(v) for k, v in outcome.best_params.items()}},
        metrics=outcome.results["best"]["metrics"],
        artifact_path=bundle["artifact_path"],
        tags={"aether.model": model.name, "aether.version": str(version)},
    )

    version_row = ModelVersion(
        model_id=model.id,
        experiment_id=experiment.id,
        version=version,
        algorithm=outcome.best_algorithm,
        params=outcome.best_params,
        metrics=outcome.results["best"]["metrics"],
        feature_names=outcome.results["features"],
        schema_info=outcome.schema_info,
        artifact_path=bundle["artifact_path"],
        reference_data_path=bundle["reference_data_path"],
        mlflow_run_id=run_id,
        role=role,
        is_current=False,
    )
    db.add(version_row)
    db.commit()
    db.refresh(version_row)
    logger.info("Registered %s v%s (%s)", model.name, version, outcome.best_algorithm)
    return version_row


def get_model(db: Session, model_id: int) -> Model:
    model = db.get(Model, model_id)
    if model is None:
        raise HTTPException(status_code=404, detail=f"Model {model_id} not found")
    return model


def get_version(db: Session, version_id: int) -> ModelVersion:
    version = db.get(ModelVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail=f"Model version {version_id} not found")
    return version


def champion_version(db: Session, model_id: int) -> ModelVersion | None:
    return db.scalar(
        select(ModelVersion)
        .where(ModelVersion.model_id == model_id, ModelVersion.role == "champion")
        .order_by(ModelVersion.version.desc())
    )


def promote_to_champion(db: Session, version: ModelVersion) -> ModelVersion:
    """Exactly one champion per model; the previous champion is archived."""
    for other in db.scalars(select(ModelVersion).where(ModelVersion.model_id == version.model_id)):
        if other.id == version.id:
            other.role = "champion"
            other.is_current = True
        elif other.role == "champion":
            other.role = "archived"
            other.is_current = False
    db.commit()
    db.refresh(version)
    return version


def compare(db: Session, version_ids: list[int]) -> dict[str, Any]:
    versions = [get_version(db, vid) for vid in version_ids]
    metric_keys = sorted({k for v in versions for k, val in (v.metrics or {}).items() if isinstance(val, (int, float))})
    return {
        "versions": [
            {
                "id": v.id,
                "model_id": v.model_id,
                "version": v.version,
                "algorithm": v.algorithm,
                "role": v.role,
                "metrics": v.metrics or {},
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
        "metric_keys": metric_keys,
    }
