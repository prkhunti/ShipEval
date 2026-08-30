import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.dependencies.db import get_db
from apps.api.models.system import System, SystemVersion
from packages.schemas.system import (
    SystemCreate,
    SystemListResponse,
    SystemResponse,
    SystemUpdate,
    SystemVersionCreate,
    SystemVersionListResponse,
    SystemVersionResponse,
)

router = APIRouter(prefix="/systems", tags=["Systems Registry"])


def _serialize_system_version(version: SystemVersion) -> SystemVersionResponse:
    return SystemVersionResponse(
        id=version.id,
        system_id=version.system_id,
        model_name=version.model_name,
        prompt_version=version.prompt_version,
        release_tag=version.release_tag,
        endpoint_override=version.endpoint_override,
        metadata=version.version_metadata,
        created_at=version.created_at,
    )


# ── Systems ───────────────────────────────────────────────────────────────────


@router.post("", response_model=SystemResponse, status_code=status.HTTP_201_CREATED)
def create_system(payload: SystemCreate, db: Session = Depends(get_db)) -> SystemResponse:
    existing = db.scalar(select(System).where(System.name == payload.name))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"System with name '{payload.name}' already exists.",
        )
    system = System(**payload.model_dump())
    db.add(system)
    db.commit()
    db.refresh(system)
    return SystemResponse.model_validate(system)


@router.get("", response_model=SystemListResponse)
def list_systems(
    type: str | None = Query(None, description="Filter by system type"),
    owner: str | None = Query(None, description="Filter by owner"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> SystemListResponse:
    q = select(System)
    if type:
        q = q.where(System.type == type)
    if owner:
        q = q.where(System.owner == owner)

    total = db.scalar(select(func.count()).select_from(q.subquery()))
    systems = db.scalars(q.offset(skip).limit(limit)).all()

    return SystemListResponse(
        total=total or 0,
        items=[SystemResponse.model_validate(s) for s in systems],
    )


@router.get("/{system_id}", response_model=SystemResponse)
def get_system(system_id: uuid.UUID, db: Session = Depends(get_db)) -> SystemResponse:
    system = db.get(System, system_id)
    if not system:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System not found.")
    return SystemResponse.model_validate(system)


@router.patch("/{system_id}", response_model=SystemResponse)
def update_system(
    system_id: uuid.UUID, payload: SystemUpdate, db: Session = Depends(get_db)
) -> SystemResponse:
    system = db.get(System, system_id)
    if not system:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System not found.")

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(system, field, value)

    db.commit()
    db.refresh(system)
    return SystemResponse.model_validate(system)


@router.delete("/{system_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_system(system_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    system = db.get(System, system_id)
    if not system:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System not found.")
    db.delete(system)
    db.commit()


# ── System Versions ───────────────────────────────────────────────────────────


@router.post(
    "/{system_id}/versions",
    response_model=SystemVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_system_version(
    system_id: uuid.UUID, payload: SystemVersionCreate, db: Session = Depends(get_db)
) -> SystemVersionResponse:
    system = db.get(System, system_id)
    if not system:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System not found.")

    payload_data = payload.model_dump()
    payload_data["version_metadata"] = payload_data.pop("metadata")

    version = SystemVersion(system_id=system_id, **payload_data)
    db.add(version)
    db.commit()
    db.refresh(version)
    return _serialize_system_version(version)


@router.get("/{system_id}/versions", response_model=SystemVersionListResponse)
def list_system_versions(
    system_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> SystemVersionListResponse:
    system = db.get(System, system_id)
    if not system:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="System not found.")

    q = select(SystemVersion).where(SystemVersion.system_id == system_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    versions = db.scalars(q.offset(skip).limit(limit)).all()

    return SystemVersionListResponse(
        total=total or 0,
        items=[_serialize_system_version(v) for v in versions],
    )


@router.get("/{system_id}/versions/{version_id}", response_model=SystemVersionResponse)
def get_system_version(
    system_id: uuid.UUID, version_id: uuid.UUID, db: Session = Depends(get_db)
) -> SystemVersionResponse:
    version = db.scalar(
        select(SystemVersion).where(
            SystemVersion.id == version_id,
            SystemVersion.system_id == system_id,
        )
    )
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="System version not found."
        )
    return _serialize_system_version(version)


@router.delete("/{system_id}/versions/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_system_version(
    system_id: uuid.UUID, version_id: uuid.UUID, db: Session = Depends(get_db)
) -> None:
    version = db.scalar(
        select(SystemVersion).where(
            SystemVersion.id == version_id,
            SystemVersion.system_id == system_id,
        )
    )
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="System version not found."
        )
    db.delete(version)
    db.commit()
