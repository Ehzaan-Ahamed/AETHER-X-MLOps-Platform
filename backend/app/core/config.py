"""Central application configuration.

Every value can be overridden with an environment variable (or a .env file
next to the repository root).  Nothing secret is hardcoded in source.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]          # <repo>/backend
REPO_ROOT = BASE_DIR.parent                              # <repo>


def _load_dotenv() -> None:
    """Minimal .env loader (no third-party dependency, never overwrites env vars)."""
    for candidate in (REPO_ROOT / ".env", BASE_DIR / ".env"):
        if not candidate.exists():
            continue
        for raw in candidate.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


_load_dotenv()


def _get_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _get_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


class Settings:
    """Runtime settings singleton."""

    APP_NAME: str = os.getenv("APP_NAME", "AETHER-X")
    APP_ENV: str = os.getenv("APP_ENV", "development")
    DEBUG: bool = _get_bool("DEBUG", True)
    API_PREFIX: str = os.getenv("API_PREFIX", "/api")
    VERSION: str = "1.0.0"

    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-only-insecure-secret-change-me")
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = _get_int("ACCESS_TOKEN_EXPIRE_MINUTES", 720)

    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./aether.db")

    ARTIFACT_DIR: Path = Path(os.getenv("ARTIFACT_DIR", str(BASE_DIR / "artifacts")))
    MAX_UPLOAD_MB: int = _get_int("MAX_UPLOAD_MB", 50)

    MLFLOW_TRACKING_URI: str = os.getenv("MLFLOW_TRACKING_URI", str(REPO_ROOT / "mlruns"))
    MLFLOW_ENABLED: bool = _get_bool("MLFLOW_ENABLED", True)
    OPTUNA_TRIALS: int = _get_int("OPTUNA_TRIALS", 8)

    DRIFT_SHARE_THRESHOLD: float = _get_float("DRIFT_SHARE_THRESHOLD", 0.3)
    DRIFT_SEVERITY_CRITICAL: float = _get_float("DRIFT_SEVERITY_CRITICAL", 0.5)
    DRIFT_PVALUE: float = _get_float("DRIFT_PVALUE", 0.05)
    RETRAIN_MIN_IMPROVEMENT: float = _get_float("RETRAIN_MIN_IMPROVEMENT", 0.01)
    RETRAIN_GUARDRAIL_TOLERANCE: float = _get_float("RETRAIN_GUARDRAIL_TOLERANCE", 0.05)

    DEFAULT_SEED: int = _get_int("DEFAULT_SEED", 42)
    MAX_PREDICTION_BATCH: int = _get_int("MAX_PREDICTION_BATCH", 500)

    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "")

    @property
    def cors_origins(self) -> list[str]:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        return [item.strip() for item in raw.split(",") if item.strip()]

    @property
    def models_dir(self) -> Path:
        return self.ARTIFACT_DIR / "models"

    @property
    def datasets_dir(self) -> Path:
        return self.ARTIFACT_DIR / "datasets"

    @property
    def reports_dir(self) -> Path:
        return self.ARTIFACT_DIR / "reports"

    def ensure_dirs(self) -> None:
        for path in (self.models_dir, self.datasets_dir, self.reports_dir):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
