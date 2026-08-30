import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.dependencies.db import get_db
from apps.api.models.dataset import Dataset, DatasetCase
from packages.datasets.validator import validate_case, validate_cases_bulk
from packages.schemas.dataset import (
    DatasetCaseBulkCreate,
    DatasetCaseCreate,
    DatasetCaseListResponse,
    DatasetCaseResponse,
    DatasetCreate,
    DatasetListResponse,
    DatasetResponse,
    DatasetUpdate,
    SuiteType,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


# ── Datasets ──────────────────────────────────────────────────────────────────


@router.post("", response_model=DatasetResponse, status_code=status.HTTP_201_CREATED)
def create_dataset(payload: DatasetCreate, db: Session = Depends(get_db)) -> DatasetResponse:
    dataset = Dataset(**payload.model_dump())
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return DatasetResponse.model_validate(dataset)


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    suite: SuiteType | None = Query(None, description="Filter by eval suite"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DatasetListResponse:
    q = select(Dataset)
    if suite:
        q = q.where(Dataset.suite == suite)

    total = db.scalar(select(func.count()).select_from(q.subquery()))
    datasets = db.scalars(q.offset(skip).limit(limit)).all()

    return DatasetListResponse(
        total=total or 0,
        items=[DatasetResponse.model_validate(d) for d in datasets],
    )


@router.get("/{dataset_id}", response_model=DatasetResponse)
def get_dataset(dataset_id: uuid.UUID, db: Session = Depends(get_db)) -> DatasetResponse:
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    return DatasetResponse.model_validate(dataset)


@router.patch("/{dataset_id}", response_model=DatasetResponse)
def update_dataset(
    dataset_id: uuid.UUID, payload: DatasetUpdate, db: Session = Depends(get_db)
) -> DatasetResponse:
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(dataset, field, value)

    db.commit()
    db.refresh(dataset)
    return DatasetResponse.model_validate(dataset)


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(dataset_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    db.delete(dataset)
    db.commit()


# ── Dataset Cases ─────────────────────────────────────────────────────────────


def _get_dataset_or_404(dataset_id: uuid.UUID, db: Session) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    return dataset


@router.post(
    "/{dataset_id}/cases",
    response_model=DatasetCaseResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_case(
    dataset_id: uuid.UUID, payload: DatasetCaseCreate, db: Session = Depends(get_db)
) -> DatasetCaseResponse:
    dataset = _get_dataset_or_404(dataset_id, db)

    errors = validate_case(dataset.suite, payload.input, payload.expected)
    if errors:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": "Case validation failed", "errors": errors},
        )

    case = DatasetCase(dataset_id=dataset_id, **payload.model_dump())
    db.add(case)
    db.commit()
    db.refresh(case)
    return DatasetCaseResponse.model_validate(case)


@router.post(
    "/{dataset_id}/cases/bulk",
    response_model=DatasetCaseListResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_cases_bulk(
    dataset_id: uuid.UUID, payload: DatasetCaseBulkCreate, db: Session = Depends(get_db)
) -> DatasetCaseListResponse:
    dataset = _get_dataset_or_404(dataset_id, db)

    raw_cases = [c.model_dump() for c in payload.cases]
    failures = validate_cases_bulk(dataset.suite, raw_cases)
    if failures:
        detail = [{"index": idx, "errors": errs} for idx, errs in sorted(failures.items())]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": "Bulk case validation failed", "failures": detail},
        )

    cases = [DatasetCase(dataset_id=dataset_id, **c) for c in raw_cases]
    db.add_all(cases)
    db.commit()
    for c in cases:
        db.refresh(c)

    return DatasetCaseListResponse(
        total=len(cases),
        items=[DatasetCaseResponse.model_validate(c) for c in cases],
    )


@router.get("/{dataset_id}/cases", response_model=DatasetCaseListResponse)
def list_cases(
    dataset_id: uuid.UUID,
    severity: str | None = Query(None, description="Filter by severity"),
    source: str | None = Query(None, description="Filter by source"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> DatasetCaseListResponse:
    _get_dataset_or_404(dataset_id, db)

    q = select(DatasetCase).where(DatasetCase.dataset_id == dataset_id)
    if severity:
        q = q.where(DatasetCase.severity == severity)
    if source:
        q = q.where(DatasetCase.source == source)
    q = q.order_by(DatasetCase.order)

    total = db.scalar(select(func.count()).select_from(q.subquery()))
    cases = db.scalars(q.offset(skip).limit(limit)).all()

    return DatasetCaseListResponse(
        total=total or 0,
        items=[DatasetCaseResponse.model_validate(c) for c in cases],
    )


@router.get("/{dataset_id}/cases/{case_id}", response_model=DatasetCaseResponse)
def get_case(
    dataset_id: uuid.UUID, case_id: uuid.UUID, db: Session = Depends(get_db)
) -> DatasetCaseResponse:
    case = db.scalar(
        select(DatasetCase).where(
            DatasetCase.id == case_id,
            DatasetCase.dataset_id == dataset_id,
        )
    )
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    return DatasetCaseResponse.model_validate(case)


@router.delete("/{dataset_id}/cases/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(dataset_id: uuid.UUID, case_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    case = db.scalar(
        select(DatasetCase).where(
            DatasetCase.id == case_id,
            DatasetCase.dataset_id == dataset_id,
        )
    )
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    db.delete(case)
    db.commit()
