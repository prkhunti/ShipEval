"""
ORM models for evaluation runs and per-case results.

EvalRun   — one record per suite execution (covers N cases).
            Holds aggregate metrics and the gate verdict.

EvalCaseResult — one record per (run, case) pair.
            Soft reference to dataset_cases.id — no FK so case records
            can be updated or deleted without breaking run history.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from apps.api.dependencies.db import Base


def _utcnow() -> datetime:
    return datetime.now(UTC)


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # ── Provenance ────────────────────────────────────────────────────────────
    # Nullable: runs can be created against a dataset that no longer exists,
    # or against ad-hoc cases with no registered dataset.
    system_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("systems.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    system_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("system_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("datasets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # ── Configuration ─────────────────────────────────────────────────────────
    suite: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    judge_type: Mapped[str] = mapped_column(String(64), nullable=False)
    judge_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    judge_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Who or what triggered this run: "api", "worker", "ci", a user name, etc.
    triggered_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tags: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)

    # ── Lifecycle ─────────────────────────────────────────────────────────────
    # pending → running → completed | failed
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Gate ──────────────────────────────────────────────────────────────────
    gate_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True, index=True)
    # Threshold config used for this run
    thresholds: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # List of ThresholdViolation dicts
    violations: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    # ── Aggregate metrics (denormalised for fast filtering/sorting) ────────────
    total_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passed_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failed_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    partial_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_cases: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mean_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    pass_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    critical_pass_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Full SuiteMetrics.to_dict() blob for the dashboard
    summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    results: Mapped[list["EvalCaseResult"]] = relationship(
        "EvalCaseResult", back_populates="run", cascade="all, delete-orphan"
    )


class EvalCaseResult(Base):
    __tablename__ = "eval_case_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("eval_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Soft reference — no FK; dataset_cases rows may be updated or removed.
    case_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    suite: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    judge_type: Mapped[str] = mapped_column(String(64), nullable=False)

    # pass | partial | fail | error
    verdict: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    output_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    response_metadata: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
        default=dict,
    )
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    judge_error: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Full JudgeResult.details dict
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    run: Mapped["EvalRun"] = relationship("EvalRun", back_populates="results")
