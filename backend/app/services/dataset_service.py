"""Dataset Intelligence Engine: validated upload, profiling, preview."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.ml_engine.preprocessing import (
    SUPPORTED_EXTENSIONS,
    analyze_dataframe,
    infer_task_type,
    load_dataframe,
)
from app.models import Dataset, User

logger = get_logger(__name__)


def _safe_name(filename: str) -> str:
    keep = "".join(ch for ch in filename if ch.isalnum() or ch in "._- ").strip()
    return keep or "dataset.csv"


async def save_upload(file: UploadFile, db: Session, user: User, name: str | None = None) -> Dataset:
    filename = _safe_name(file.filename or "dataset.csv")
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{suffix}'. Upload a CSV or Excel file.",
        )

    settings.ensure_dirs()
    target = settings.datasets_dir / f"{pd.Timestamp.utcnow().strftime('%Y%m%d%H%M%S%f')}_{filename}"
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024

    size = 0
    try:
        with target.open("wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds the {settings.MAX_UPLOAD_MB} MB upload limit.",
                    )
                buffer.write(chunk)
    except HTTPException:
        target.unlink(missing_ok=True)
        raise
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not read the uploaded file: {exc}")

    if size == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    try:
        df = load_dataframe(target)
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Could not parse the dataset: {exc}")

    if df.empty or df.shape[1] == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The dataset has no rows or no columns.")

    analysis = analyze_dataframe(df)
    dataset = Dataset(
        name=name or Path(filename).stem,
        original_filename=filename,
        file_path=str(target),
        file_size_bytes=size,
        n_rows=int(df.shape[0]),
        n_columns=int(df.shape[1]),
        analysis=analysis,
        owner_id=user.id,
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    logger.info("Dataset %s stored (%s rows x %s cols)", dataset.id, dataset.n_rows, dataset.n_columns)
    return dataset


def get_dataset(db: Session, dataset_id: int) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_id} not found")
    return dataset


def dataset_frame(dataset: Dataset) -> pd.DataFrame:
    path = Path(dataset.file_path)
    if not path.exists():
        raise HTTPException(status_code=410, detail="The dataset file is no longer available on disk.")
    return load_dataframe(path)


def reanalyze(db: Session, dataset: Dataset, target_column: str | None = None) -> dict[str, Any]:
    df = dataset_frame(dataset)
    analysis = analyze_dataframe(df, target_column)
    dataset.analysis = analysis
    dataset.n_rows, dataset.n_columns = int(df.shape[0]), int(df.shape[1])
    db.commit()
    return analysis


def preview(dataset: Dataset, limit: int = 25) -> dict[str, Any]:
    df = dataset_frame(dataset)
    head = df.head(limit)
    return {
        "columns": [str(c) for c in head.columns],
        "rows": head.astype(object).where(pd.notna(head), None).to_dict(orient="records"),
        "total_rows": int(df.shape[0]),
    }


def set_training_config(db: Session, dataset: Dataset, task_type: str | None, target_column: str | None) -> Dataset:
    if target_column is not None:
        df = dataset_frame(dataset).head(50)
        if target_column not in df.columns:
            raise HTTPException(status_code=400, detail=f"Column '{target_column}' does not exist in this dataset.")
        dataset.target_column = target_column
        if task_type is None:
            dataset.task_type = infer_task_type(dataset_frame(dataset)[target_column])
    if task_type is not None:
        if task_type not in {"classification", "regression"}:
            raise HTTPException(status_code=400, detail="task_type must be 'classification' or 'regression'.")
        dataset.task_type = task_type
    db.commit()
    db.refresh(dataset)
    return dataset


def delete_dataset(db: Session, dataset: Dataset) -> None:
    path = Path(dataset.file_path)
    db.delete(dataset)
    db.commit()
    if path.exists():
        path.unlink(missing_ok=True)


def duplicate_copy(source: Dataset, db: Session, user: User, name: str) -> Dataset:
    """Copy an existing dataset file (used by the sample-data loader)."""
    src = Path(source.file_path)
    dst = settings.datasets_dir / f"{pd.Timestamp.utcnow().strftime('%Y%m%d%H%M%S%f')}_{src.name}"
    shutil.copy2(src, dst)
    clone = Dataset(
        name=name,
        original_filename=source.original_filename,
        file_path=str(dst),
        file_size_bytes=dst.stat().st_size,
        n_rows=source.n_rows,
        n_columns=source.n_columns,
        analysis=source.analysis,
        owner_id=user.id,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return clone


def list_datasets(db: Session, limit: int = 100) -> list[Dataset]:
    return list(db.scalars(select(Dataset).order_by(Dataset.created_at.desc()).limit(limit)))
