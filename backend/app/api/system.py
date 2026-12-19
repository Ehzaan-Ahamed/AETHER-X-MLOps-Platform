"""Platform health, capabilities and configuration endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import get_current_user
from app.database.session import get_db
from app.ml_engine.algorithms import XGBOOST_AVAILABLE
from app.ml_engine.trainer import OPTUNA_AVAILABLE
from app.models import User
from app.registry.tracking import MLFLOW_AVAILABLE, tracking_backend

router = APIRouter(prefix="/system", tags=["System"])

try:  # optional dependency
    from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

    PROMETHEUS_AVAILABLE = True
except Exception:  # pragma: no cover
    PROMETHEUS_AVAILABLE = False

try:  # optional dependency
    import evidently  # noqa: F401

    EVIDENTLY_AVAILABLE = True
except Exception:  # pragma: no cover
    EVIDENTLY_AVAILABLE = False


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        db.execute(text("SELECT 1"))
        database_ok = True
    except Exception:  # pragma: no cover
        database_ok = False
    return {
        "status": "ok" if database_ok else "degraded",
        "app": settings.APP_NAME,
        "version": settings.VERSION,
        "environment": settings.APP_ENV,
        "database": {"connected": database_ok, "dialect": db.bind.dialect.name if db.bind else None},
        "capabilities": {
            "xgboost": XGBOOST_AVAILABLE,
            "optuna": OPTUNA_AVAILABLE,
            "mlflow": MLFLOW_AVAILABLE,
            "evidently": EVIDENTLY_AVAILABLE,
            "prometheus": PROMETHEUS_AVAILABLE,
            "llm_narrative": bool(settings.LLM_API_KEY and settings.LLM_BASE_URL and settings.LLM_MODEL),
        },
        "tracking_backend": tracking_backend(),
    }


@router.get("/settings")
def public_settings(_: User = Depends(get_current_user)) -> dict[str, Any]:
    """Non-secret configuration the dashboard may display."""
    return {
        "app_name": settings.APP_NAME,
        "version": settings.VERSION,
        "environment": settings.APP_ENV,
        "max_upload_mb": settings.MAX_UPLOAD_MB,
        "max_prediction_batch": settings.MAX_PREDICTION_BATCH,
        "drift": {
            "share_threshold": settings.DRIFT_SHARE_THRESHOLD,
            "critical_share": settings.DRIFT_SEVERITY_CRITICAL,
            "p_value": settings.DRIFT_PVALUE,
        },
        "retraining": {
            "min_improvement": settings.RETRAIN_MIN_IMPROVEMENT,
            "guardrail_tolerance": settings.RETRAIN_GUARDRAIL_TOLERANCE,
            "optuna_trials": settings.OPTUNA_TRIALS,
        },
        "tracking_backend": tracking_backend(),
        "mlflow_tracking_uri": settings.MLFLOW_TRACKING_URI if MLFLOW_AVAILABLE else None,
    }


@router.get("/metrics", response_class=PlainTextResponse)
def metrics() -> PlainTextResponse:
    if not PROMETHEUS_AVAILABLE:  # pragma: no cover
        return PlainTextResponse("# prometheus_client is not installed\n", status_code=200)
    return PlainTextResponse(generate_latest().decode("utf-8"), media_type=CONTENT_TYPE_LATEST)
