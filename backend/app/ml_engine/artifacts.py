"""Model artifact persistence (joblib) + reference data for drift detection."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from app.core.config import settings


def version_dir(model_id: int, version: int) -> Path:
    path = settings.models_dir / f"model_{model_id}" / f"v{version}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_model_bundle(
    model_id: int,
    version: int,
    pipeline: Any,
    schema_info: dict[str, Any],
    reference_df: pd.DataFrame,
    metadata: dict[str, Any],
) -> dict[str, str]:
    """Persist pipeline, input schema, reference sample and metadata."""
    directory = version_dir(model_id, version)
    artifact_path = directory / "model.joblib"
    reference_path = directory / "reference_data.csv"
    schema_path = directory / "schema.json"
    metadata_path = directory / "metadata.json"

    joblib.dump(pipeline, artifact_path)
    reference_df.to_csv(reference_path, index=False)
    schema_path.write_text(json.dumps(schema_info, indent=2), encoding="utf-8")
    metadata_path.write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")

    return {
        "artifact_path": str(artifact_path),
        "reference_data_path": str(reference_path),
        "schema_path": str(schema_path),
        "metadata_path": str(metadata_path),
    }


def load_model(artifact_path: str) -> Any:
    path = Path(artifact_path)
    if not path.exists():
        raise FileNotFoundError(f"Model artifact not found: {path}")
    return joblib.load(path)


def load_reference_data(reference_data_path: str | None) -> pd.DataFrame | None:
    if not reference_data_path:
        return None
    path = Path(reference_data_path)
    if not path.exists():
        return None
    return pd.read_csv(path)


def load_metadata(artifact_path: str) -> dict[str, Any]:
    path = Path(artifact_path).parent / "metadata.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
