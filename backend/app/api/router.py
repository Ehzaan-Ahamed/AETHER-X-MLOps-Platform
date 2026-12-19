"""Aggregates every API router under the configured prefix."""
from __future__ import annotations

from fastapi import APIRouter

from app.api import (
    auth,
    datasets,
    deployments,
    incidents,
    models,
    monitoring,
    predict,
    reports,
    retraining,
    system,
    training,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(datasets.router)
api_router.include_router(training.router)
api_router.include_router(models.router)
api_router.include_router(deployments.router)
api_router.include_router(predict.router)
api_router.include_router(monitoring.router)
api_router.include_router(incidents.router)
api_router.include_router(retraining.router)
api_router.include_router(reports.router)
api_router.include_router(system.router)
