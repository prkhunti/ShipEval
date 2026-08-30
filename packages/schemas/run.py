"""
Pydantic schemas for eval runs and case results.

RunCreate       — body for POST /runs (start a run)
RunUpdate       — body for PATCH /runs/{id} (worker reports completion)
RunResponse     — response for any single-run read
RunListResponse — response for GET /runs

CaseResultCreate     — single case result (used in bulk insert)
CaseResultBulkCreate — body for POST /runs/{id}/results/bulk
CaseResultResponse   — response for a single case result read
CaseResultListResponse
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["pending", "running", "completed", "failed"]


# ── Run ───────────────────────────────────────────────────────────────────────


class RunCreate(BaseModel):
    suite: str = Field(..., description="Eval suite: groundedness | injection | refusal | …")
    judge_type: str = Field("rule_based", description="Judge strategy used")
    judge_provider: str | None = Field(
        None,
        description="Allowlisted provider for LLM or hybrid judging",
    )
    judge_model: str | None = Field(
        None,
        description="Allowlisted model for LLM or hybrid judging",
    )
    system_id: uuid.UUID | None = None
    system_version_id: uuid.UUID | None = None
    dataset_id: uuid.UUID | None = None
    triggered_by: str | None = Field(
        None, description="User, service, or CI job that triggered the run"
    )
    tags: dict[str, str] = Field(default_factory=dict)


class RunUpdate(BaseModel):
    """
    Partial update posted by the worker when a run completes.
    All fields are optional — the worker may update status first,
    then push metrics, or do it all in one PATCH.
    """

    status: RunStatus | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    gate_passed: bool | None = None
    thresholds: dict[str, Any] | None = None
    violations: list[dict[str, Any]] | None = None

    # Aggregate metrics
    total_cases: int | None = None
    passed_cases: int | None = None
    failed_cases: int | None = None
    partial_cases: int | None = None
    error_cases: int | None = None
    mean_score: float | None = None
    pass_rate: float | None = None
    critical_pass_rate: float | None = None
    mean_latency_ms: float | None = None
    # Full SuiteMetrics.to_dict() blob
    summary: dict[str, Any] | None = None


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    suite: str
    judge_type: str
    judge_provider: str | None
    judge_model: str | None
    status: str
    task_id: str | None
    error_message: str | None
    system_id: uuid.UUID | None
    system_version_id: uuid.UUID | None
    dataset_id: uuid.UUID | None
    triggered_by: str | None
    tags: dict | None

    gate_passed: bool | None
    thresholds: dict | None
    violations: list | None

    total_cases: int | None
    passed_cases: int | None
    failed_cases: int | None
    partial_cases: int | None
    error_cases: int | None
    mean_score: float | None
    pass_rate: float | None
    critical_pass_rate: float | None
    mean_latency_ms: float | None
    summary: dict | None

    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class RunListResponse(BaseModel):
    total: int
    items: list[RunResponse]


# ── Case results ──────────────────────────────────────────────────────────────


class CaseResultCreate(BaseModel):
    case_id: uuid.UUID | None = None
    suite: str
    severity: str = "medium"
    judge_type: str
    verdict: str = Field(..., description="pass | partial | fail | error")
    score: float = Field(..., ge=0.0, le=1.0)
    rationale: str = ""
    output_text: str = ""
    response_metadata: dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
    judge_error: bool = False
    details: dict[str, Any] = Field(default_factory=dict)


class CaseResultBulkCreate(BaseModel):
    results: list[CaseResultCreate] = Field(..., min_length=1)


class CaseResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    case_id: uuid.UUID | None
    suite: str
    severity: str
    judge_type: str
    verdict: str
    score: float
    rationale: str
    output_text: str
    response_metadata: dict | None
    latency_ms: float
    judge_error: bool
    details: dict | None
    created_at: datetime


class CaseResultListResponse(BaseModel):
    total: int
    items: list[CaseResultResponse]
