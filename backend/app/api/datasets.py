"""Module 2 — dataset intelligence."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_role
from app.database.session import get_db
from app.models import Dataset, User
from app.schemas.dataset import DatasetDetail, DatasetOut, DatasetPreview, DatasetUpdateRequest
from app.services import dataset_service

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.post("/upload", response_model=DatasetDetail, status_code=201)
async def upload_dataset(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("ml_engineer")),
) -> Dataset:
    return await dataset_service.save_upload(file, db, user, name)


@router.get("", response_model=list[DatasetOut])
def list_datasets(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Dataset]:
    return dataset_service.list_datasets(db, limit)


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Dataset:
    return dataset_service.get_dataset(db, dataset_id)


@router.get("/{dataset_id}/analysis")
def get_analysis(
    dataset_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    dataset = dataset_service.get_dataset(db, dataset_id)
    if not dataset.analysis:
        return dataset_service.reanalyze(db, dataset, dataset.target_column)
    return dataset.analysis


@router.get("/{dataset_id}/preview", response_model=DatasetPreview)
def preview_dataset(
    dataset_id: int,
    limit: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    dataset = dataset_service.get_dataset(db, dataset_id)
    return dataset_service.preview(dataset, limit)


@router.patch("/{dataset_id}", response_model=DatasetDetail)
def update_dataset(
    dataset_id: int,
    payload: DatasetUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_role("ml_engineer")),
) -> Dataset:
    dataset = dataset_service.get_dataset(db, dataset_id)
    if payload.name:
        dataset.name = payload.name
        db.commit()
    return dataset_service.set_training_config(db, dataset, payload.task_type, payload.target_column)


@router.post("/{dataset_id}/reanalyze", response_model=DatasetDetail)
def reanalyze_dataset(
    dataset_id: int,
    target_column: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_role("ml_engineer")),
) -> Dataset:
    dataset = dataset_service.get_dataset(db, dataset_id)
    dataset_service.reanalyze(db, dataset, target_column)
    db.refresh(dataset)
    return dataset


@router.delete("/{dataset_id}", status_code=204)
def delete_dataset(
    dataset_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_role("admin")),
) -> None:
    dataset = dataset_service.get_dataset(db, dataset_id)
    dataset_service.delete_dataset(db, dataset)
