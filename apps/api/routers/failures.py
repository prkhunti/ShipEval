"""
Failure explorer endpoints.

These endpoints provide cross-run visibility into case failures — answering
questions like "which cases keep failing?", "how has the pass rate trended?",
and "show me all critical failures this week".

All reads are against EvalRun + EvalCaseResult. No writes.

Endpoints
─────────
  GET /failures                  Cross-run failure listing with rich filters.
  GET /failures/summary          Aggregate breakdown by suite / severity / verdict.
  GET /failures/trends           Pass-rate trend per run, for charting.
  GET /failures/cases/{case_id}  History of one case_id across all runs.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api.dependencies.db import get_db
from apps.api.models.run import EvalCaseResult, EvalRun
from packages.schemas.failures import (
    CaseHistoryItem,
    CaseHistoryResponse,
    FailureItem,
    FailureListResponse,
    FailureSummaryResponse,
    FailureTrendPoint,
    FailureTrendResponse,
    SeverityCount,
    SuiteFailureCount,
    VerdictCount,
)

router = APIRouter(prefix="/failures", tags=["Failure Explorer"])

# Verdicts considered "failures" by default
_FAILURE_VERDICTS = ("fail", "partial", "error")


# ── Helpers ───────────────────────────────────────────────────────────────────


def _apply_result_filters(
    q,
    *,
    suite: str | None,
    severity: str | None,
    judge_error: bool | None,
    gate_passed: bool | None,
    from_date: datetime | None,
    to_date: datetime | None,
    verdicts: list[str],
):
    """Apply common filter clauses to a joined EvalCaseResult + EvalRun query."""
    q = q.where(EvalCaseResult.verdict.in_(verdicts))
    if suite:
        q = q.where(EvalCaseResult.suite == suite)
    if severity:
        q = q.where(EvalCaseResult.severity == severity)
    if judge_error is not None:
        q = q.where(EvalCaseResult.judge_error == judge_error)
    if gate_passed is not None:
        q = q.where(EvalRun.gate_passed == gate_passed)
    if from_date:
        q = q.where(EvalCaseResult.created_at >= from_date)
    if to_date:
        q = q.where(EvalCaseResult.created_at <= to_date)
    return q


# ── GET /failures ──────────────────────────────────────────────────────────────


@router.get("", response_model=FailureListResponse)
def list_failures(
    suite: str | None = Query(None, description="Filter by eval suite"),
    severity: str | None = Query(None, description="Filter by severity"),
    verdict: str | None = Query(
        None,
        description="Comma-separated verdicts to include. Default: fail,partial,error",
    ),
    judge_error: bool | None = Query(None, description="Filter by judge error flag"),
    gate_passed: bool | None = Query(None, description="Filter by parent run gate verdict"),
    from_date: datetime | None = Query(
        None, description="UTC datetime — include results on or after"
    ),
    to_date: datetime | None = Query(
        None, description="UTC datetime — include results on or before"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> FailureListResponse:
    target_verdicts = (
        [v.strip() for v in verdict.split(",") if v.strip()] if verdict else list(_FAILURE_VERDICTS)
    )

    base_join = select(EvalCaseResult, EvalRun).join(EvalRun, EvalCaseResult.run_id == EvalRun.id)
    filtered = _apply_result_filters(
        base_join,
        suite=suite,
        severity=severity,
        judge_error=judge_error,
        gate_passed=gate_passed,
        from_date=from_date,
        to_date=to_date,
        verdicts=target_verdicts,
    )

    # Use a separate count query to keep the listing query straightforward.
    count_q = _apply_result_filters(
        select(func.count(EvalCaseResult.id)).join(EvalRun, EvalCaseResult.run_id == EvalRun.id),
        suite=suite,
        severity=severity,
        judge_error=judge_error,
        gate_passed=gate_passed,
        from_date=from_date,
        to_date=to_date,
        verdicts=target_verdicts,
    )
    total = db.scalar(count_q) or 0

    rows = db.execute(
        filtered.order_by(EvalCaseResult.score.asc(), EvalCaseResult.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()

    items = [
        FailureItem(
            id=result.id,
            run_id=result.run_id,
            case_id=result.case_id,
            suite=result.suite,
            severity=result.severity,
            judge_type=result.judge_type,
            verdict=result.verdict,
            score=result.score,
            rationale=result.rationale,
            latency_ms=result.latency_ms,
            judge_error=result.judge_error,
            details=result.details,
            created_at=result.created_at,
            run_status=run.status,
            run_triggered_by=run.triggered_by,
            run_created_at=run.created_at,
            gate_passed=run.gate_passed,
        )
        for result, run in rows
    ]

    return FailureListResponse(total=total, items=items)


# ── GET /failures/summary ──────────────────────────────────────────────────────


@router.get("/summary", response_model=FailureSummaryResponse)
def failure_summary(
    suite: str | None = Query(None),
    from_date: datetime | None = Query(None),
    to_date: datetime | None = Query(None),
    db: Session = Depends(get_db),
) -> FailureSummaryResponse:
    # Shared scope: suite + date range, all verdicts
    def _scope(q):
        if suite:
            q = q.where(EvalCaseResult.suite == suite)
        if from_date:
            q = q.where(EvalCaseResult.created_at >= from_date)
        if to_date:
            q = q.where(EvalCaseResult.created_at <= to_date)
        return q

    # Total failure-verdict rows within scope
    total_failures: int = (
        db.scalar(
            _scope(
                select(func.count(EvalCaseResult.id))
                .join(EvalRun, EvalCaseResult.run_id == EvalRun.id)
                .where(EvalCaseResult.verdict.in_(_FAILURE_VERDICTS))
            )
        )
        or 0
    )

    # By suite — two separate counts then merged in Python.
    total_by_suite_rows = (
        db.execute(
            _scope(
                select(EvalCaseResult.suite, func.count(EvalCaseResult.id)).join(
                    EvalRun, EvalCaseResult.run_id == EvalRun.id
                )
            ).group_by(EvalCaseResult.suite)
        )
        .tuples()
        .all()
    )
    total_by_suite = {str(suite_name): int(count) for suite_name, count in total_by_suite_rows}

    fail_by_suite_rows = (
        db.execute(
            _scope(
                select(EvalCaseResult.suite, func.count(EvalCaseResult.id))
                .join(EvalRun, EvalCaseResult.run_id == EvalRun.id)
                .where(EvalCaseResult.verdict.in_(_FAILURE_VERDICTS))
            ).group_by(EvalCaseResult.suite)
        )
        .tuples()
        .all()
    )
    fail_by_suite = {str(suite_name): int(count) for suite_name, count in fail_by_suite_rows}

    by_suite = sorted(
        [
            SuiteFailureCount(
                suite=s,
                total_results=total,
                failure_count=fail_by_suite.get(s, 0),
                failure_rate=round(fail_by_suite.get(s, 0) / total, 4) if total else 0.0,
            )
            for s, total in total_by_suite.items()
        ],
        key=lambda x: x.failure_count,
        reverse=True,
    )

    # By severity — only failure-verdict rows
    severity_rows = db.execute(
        _scope(
            select(EvalCaseResult.severity, func.count(EvalCaseResult.id).label("count"))
            .join(EvalRun, EvalCaseResult.run_id == EvalRun.id)
            .where(EvalCaseResult.verdict.in_(_FAILURE_VERDICTS))
        )
        .group_by(EvalCaseResult.severity)
        .order_by(func.count(EvalCaseResult.id).desc())
    ).all()
    by_severity = [
        SeverityCount(severity=severity, count=count)
        for severity, count in severity_rows
    ]

    # By verdict — breakdown within failure-verdict rows
    verdict_rows = db.execute(
        _scope(
            select(EvalCaseResult.verdict, func.count(EvalCaseResult.id).label("count"))
            .join(EvalRun, EvalCaseResult.run_id == EvalRun.id)
            .where(EvalCaseResult.verdict.in_(_FAILURE_VERDICTS))
        )
        .group_by(EvalCaseResult.verdict)
        .order_by(func.count(EvalCaseResult.id).desc())
    ).all()
    by_verdict = [
        VerdictCount(verdict=verdict, count=count)
        for verdict, count in verdict_rows
    ]

    return FailureSummaryResponse(
        total_failures=total_failures,
        by_suite=by_suite,
        by_severity=by_severity,
        by_verdict=by_verdict,
    )


# ── GET /failures/trends ───────────────────────────────────────────────────────


@router.get("/trends", response_model=FailureTrendResponse)
def failure_trends(
    suite: str | None = Query(None, description="Filter to a single suite"),
    limit: int = Query(20, ge=1, le=100, description="Number of most recent runs to include"),
    db: Session = Depends(get_db),
) -> FailureTrendResponse:
    q = select(EvalRun).where(EvalRun.status == "completed")
    if suite:
        q = q.where(EvalRun.suite == suite)
    q = q.order_by(EvalRun.created_at.desc()).limit(limit)

    runs = db.scalars(q).all()

    # Oldest-first so charts read left-to-right chronologically
    items = [
        FailureTrendPoint(
            run_id=run.id,
            suite=run.suite,
            run_created_at=run.created_at,
            total_cases=run.total_cases,
            failed_cases=run.failed_cases,
            pass_rate=run.pass_rate,
            gate_passed=run.gate_passed,
        )
        for run in reversed(runs)
    ]

    return FailureTrendResponse(suite=suite, items=items)


# ── GET /failures/cases/{case_id} ─────────────────────────────────────────────


@router.get("/cases/{case_id}", response_model=CaseHistoryResponse)
def case_history(
    case_id: uuid.UUID,
    suite: str | None = Query(None),
    db: Session = Depends(get_db),
) -> CaseHistoryResponse:
    q = (
        select(EvalCaseResult, EvalRun)
        .join(EvalRun, EvalCaseResult.run_id == EvalRun.id)
        .where(EvalCaseResult.case_id == case_id)
    )
    if suite:
        q = q.where(EvalCaseResult.suite == suite)
    q = q.order_by(EvalRun.created_at.desc())

    rows = db.execute(q).all()

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No results found for case_id={case_id}.",
        )

    items = [
        CaseHistoryItem(
            run_id=result.run_id,
            result_id=result.id,
            suite=result.suite,
            verdict=result.verdict,
            score=result.score,
            rationale=result.rationale,
            judge_error=result.judge_error,
            run_created_at=run.created_at,
        )
        for result, run in rows
    ]

    pass_count = sum(1 for i in items if i.verdict == "pass")
    fail_count = sum(1 for i in items if i.verdict in ("fail", "partial"))
    error_count = sum(1 for i in items if i.verdict == "error")

    return CaseHistoryResponse(
        case_id=case_id,
        total=len(items),
        pass_count=pass_count,
        fail_count=fail_count,
        error_count=error_count,
        items=items,
    )
