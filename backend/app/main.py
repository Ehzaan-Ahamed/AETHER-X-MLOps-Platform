"""AETHER-X — application entry point.

Run locally:   uvicorn app.main:app --reload --port 8000
Swagger docs:  http://localhost:8000/docs
"""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.database.init_db import init_database

configure_logging("DEBUG" if settings.DEBUG else "INFO")
logger = get_logger(__name__)

try:  # optional dependency
    from prometheus_client import Counter, Histogram

    REQUEST_COUNT = Counter("aetherx_requests_total", "HTTP requests", ["method", "path", "status"])
    REQUEST_LATENCY = Histogram("aetherx_request_seconds", "HTTP request latency", ["path"])
    PROMETHEUS_AVAILABLE = True
except Exception:  # pragma: no cover
    REQUEST_COUNT = REQUEST_LATENCY = None
    PROMETHEUS_AVAILABLE = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s (%s)", settings.APP_NAME, settings.VERSION, settings.APP_ENV)
    init_database()
    yield
    logger.info("%s shutting down", settings.APP_NAME)


app = FastAPI(
    title="AETHER-X API",
    version=settings.VERSION,
    description=(
        "An intelligent MLOps framework for continuous model monitoring, drift detection "
        "and adaptive retraining.\n\n"
        "Workflow: upload dataset → automated training → registry → deployment → "
        "prediction monitoring → drift detection → incident → retraining → human approval."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def instrument_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    if PROMETHEUS_AVAILABLE:
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        REQUEST_COUNT.labels(request.method, path, response.status_code).inc()
        REQUEST_LATENCY.labels(path).observe(elapsed)
    response.headers["X-Process-Time-Ms"] = f"{elapsed * 1000:.2f}"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:  # pragma: no cover
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check the backend logs for the traceback."},
    )


app.include_router(api_router, prefix=settings.API_PREFIX)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get("/api", tags=["System"])
def api_index() -> dict[str, str]:
    return {
        "name": settings.APP_NAME,
        "version": settings.VERSION,
        "docs": "/docs",
        "openapi": "/openapi.json",
    }
