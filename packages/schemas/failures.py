"""
Pydantic schemas for the failure explorer endpoints.

FailureItem            — a single failing case result enriched with run context.
FailureListResponse    — paginated list of FailureItems.
FailureSummaryResponse — aggregate breakdown (by suite, severity, verdict).
FailureTrendPoint      — one run's failure metrics for a time-series chart.
FailureTrendResponse   — ordered list of trend points.
CaseHistoryItem        — one run's result for a specific case_id.
CaseHistoryResponse    — full history of a case_id across runs.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

# ── Core item ─────────────────────────────────────────────────────────────────


class FailureItem(BaseModel):
    """A failing/partial/error case result with its parent run context."""

    model_config = ConfigDict(from_attributes=True)

    # Case result fields
    id: uuid.UUID
    run_id: uuid.UUID
    case_id: uuid.UUID | None
    suite: str
    severity: str
    judge_type: str
    verdict: str
    score: float
    rationale: str
    latency_ms: float
    judge_error: bool
    details: dict[str, Any] | None
    created_at: datetime

    # Run context (joined)
    run_status: str
    run_triggered_by: str | None
    run_created_at: datetime
    gate_passed: bool | None


class FailureListResponse(BaseModel):
    total: int
    items: list[FailureItem]


# ── Summary ───────────────────────────────────────────────────────────────────


class SuiteFailureCount(BaseModel):
    suite: str
    total_results: int
    failure_count: int
    failure_rate: float  # failure_count / total_results


class SeverityCount(BaseModel):
    severity: str
    count: int


class VerdictCount(BaseModel):
    verdict: str
    count: int


class FailureSummaryResponse(BaseModel):
    """Aggregate breakdown of failures across all matching runs."""

    total_failures: int
    by_suite: list[SuiteFailureCount]
    by_severity: list[SeverityCount]
    by_verdict: list[VerdictCount]


# ── Trends ────────────────────────────────────────────────────────────────────


class FailureTrendPoint(BaseModel):
    """Failure metrics for a single completed run — one point on a trend chart."""

    run_id: uuid.UUID
    suite: str
    run_created_at: datetime
    total_cases: int | None
    failed_cases: int | None
    pass_rate: float | None
    gate_passed: bool | None


class FailureTrendResponse(BaseModel):
    """Ordered (oldest → newest) trend points for charting pass/fail over time."""

    suite: str | None  # None when not filtered to a single suite
    items: list[FailureTrendPoint]


# ── Case history ──────────────────────────────────────────────────────────────


class CaseHistoryItem(BaseModel):
    """One run's result for a given case_id."""

    run_id: uuid.UUID
    result_id: uuid.UUID
    suite: str
    verdict: str
    score: float
    rationale: str
    judge_error: bool
    run_created_at: datetime


class CaseHistoryResponse(BaseModel):
    """Full history of one case_id across all runs, newest first."""

    case_id: uuid.UUID
    total: int
    pass_count: int
    fail_count: int
    error_count: int
    items: list[CaseHistoryItem]
