"""
API endpoints for eval run storage.

Lifecycle
─────────
  POST   /runs                         Create a pending run record.
  PATCH  /runs/{id}                    Update run (status, metrics, gate verdict).
  GET    /runs                         List runs with filters.
  GET    /runs/{id}                    Get a single run.
  DELETE /runs/{id}                    Delete a run and all its case results.

  POST   /runs/{id}/results/bulk       Bulk-insert case results (worker calls this).
  GET    /runs/{id}/results            List case results for a run.
  GET    /runs/{id}/results/{rid}      Get a single case result.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.config import settings
from apps.api.dependencies.db import get_db
from apps.api.models.run import EvalCaseResult, EvalRun
from apps.api.tasks import dispatch_eval_run
from packages.llm.catalog import ModelCatalog, ModelSpec, parse_model_specs
from packages.llm.exceptions import LLMConfigurationError
from packages.schemas.run import (
    CaseResultBulkCreate,
    CaseResultListResponse,
    CaseResultResponse,
    RunCreate,
    RunListResponse,
    RunResponse,
    RunUpdate,
)

router = APIRouter(prefix="/runs", tags=["Eval Runs"])


# ── Helpers ───────────────────────────────────────────────────────────────────


def _get_run_or_404(run_id: uuid.UUID, db: Session) -> EvalRun:
    run = db.get(EvalRun, run_id)
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found.")
    return run


# ── Runs ──────────────────────────────────────────────────────────────────────


@router.post("", response_model=RunResponse, status_code=status.HTTP_201_CREATED)
def create_run(payload: RunCreate, db: Session = Depends(get_db)) -> RunResponse:
    run_data = payload.model_dump()
    if payload.judge_type in {"llm", "hybrid"} or payload.suite == "bias":
        try:
            catalog = ModelCatalog(
                parse_model_specs(settings.llm_allowed_models),
                ModelSpec(settings.llm_provider, settings.llm_model),
            )
            selection = catalog.resolve(payload.judge_provider, payload.judge_model)
        except LLMConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from exc
        run_data["judge_provider"] = selection.provider
        run_data["judge_model"] = selection.model

    run = EvalRun(**run_data)
    db.add(run)
    db.commit()
    db.refresh(run)

    if settings.eval_run_dispatch_enabled:
        try:
            run.task_id = dispatch_eval_run(str(run.id))
        except Exception as exc:
            run.status = "failed"
            run.completed_at = datetime.now(UTC)
            run.error_message = "Evaluation run could not be dispatched"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Evaluation worker is unavailable",
            ) from exc
        db.commit()
        db.refresh(run)
    return RunResponse.model_validate(run)


@router.get("", response_model=RunListResponse)
def list_runs(
    suite: str | None = Query(None, description="Filter by eval suite"),
    status: str | None = Query(
        None, description="Filter by status: pending|running|completed|failed"
    ),
    system_id: uuid.UUID | None = Query(None),
    dataset_id: uuid.UUID | None = Query(None),
    gate_passed: bool | None = Query(None, description="Filter by gate verdict"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> RunListResponse:
    q = select(EvalRun)
    if suite:
        q = q.where(EvalRun.suite == suite)
    if status:
        q = q.where(EvalRun.status == status)
    if system_id:
        q = q.where(EvalRun.system_id == system_id)
    if dataset_id:
        q = q.where(EvalRun.dataset_id == dataset_id)
    if gate_passed is not None:
        q = q.where(EvalRun.gate_passed == gate_passed)

    q = q.order_by(EvalRun.created_at.desc())
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    runs = db.scalars(q.offset(skip).limit(limit)).all()

    return RunListResponse(
        total=total or 0,
        items=[RunResponse.model_validate(r) for r in runs],
    )


@router.get("/{run_id}", response_model=RunResponse)
def get_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> RunResponse:
    return RunResponse.model_validate(_get_run_or_404(run_id, db))


@router.patch("/{run_id}", response_model=RunResponse)
def update_run(run_id: uuid.UUID, payload: RunUpdate, db: Session = Depends(get_db)) -> RunResponse:
    run = _get_run_or_404(run_id, db)

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(run, field, value)

    db.commit()
    db.refresh(run)
    return RunResponse.model_validate(run)


@router.delete("/{run_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> None:
    run = _get_run_or_404(run_id, db)
    db.delete(run)
    db.commit()


# ── Case results ──────────────────────────────────────────────────────────────


@router.post(
    "/{run_id}/results/bulk",
    status_code=status.HTTP_201_CREATED,
)
def bulk_create_results(
    run_id: uuid.UUID,
    payload: CaseResultBulkCreate,
    db: Session = Depends(get_db),
) -> dict:
    run = _get_run_or_404(run_id, db)

    rows = [EvalCaseResult(run_id=run.id, **r.model_dump()) for r in payload.results]
    db.add_all(rows)
    db.commit()

    return {"run_id": str(run_id), "inserted": len(rows)}


@router.get("/{run_id}/results", response_model=CaseResultListResponse)
def list_results(
    run_id: uuid.UUID,
    verdict: str | None = Query(None, description="Filter by verdict: pass|partial|fail|error"),
    severity: str | None = Query(None, description="Filter by severity"),
    judge_error: bool | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> CaseResultListResponse:
    _get_run_or_404(run_id, db)

    q = select(EvalCaseResult).where(EvalCaseResult.run_id == run_id)
    if verdict:
        q = q.where(EvalCaseResult.verdict == verdict)
    if severity:
        q = q.where(EvalCaseResult.severity == severity)
    if judge_error is not None:
        q = q.where(EvalCaseResult.judge_error == judge_error)

    q = q.order_by(EvalCaseResult.score.asc())
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    results = db.scalars(q.offset(skip).limit(limit)).all()

    return CaseResultListResponse(
        total=total or 0,
        items=[CaseResultResponse.model_validate(r) for r in results],
    )


@router.get("/{run_id}/results/{result_id}", response_model=CaseResultResponse)
def get_result(
    run_id: uuid.UUID, result_id: uuid.UUID, db: Session = Depends(get_db)
) -> CaseResultResponse:
    _get_run_or_404(run_id, db)

    result = db.scalar(
        select(EvalCaseResult).where(
            EvalCaseResult.id == result_id,
            EvalCaseResult.run_id == run_id,
        )
    )
    if not result:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Result not found.")
    return CaseResultResponse.model_validate(result)
