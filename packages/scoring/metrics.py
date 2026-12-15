"""
Per-case and per-suite metric computation.

CaseMetrics wraps a single JudgeResult with derived fields (is_critical,
latency) pulled from the Case and AdapterResponse.

SuiteMetrics aggregates across all CaseMetrics in a run.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from packages.adapters.base import AdapterResponse
    from packages.datasets.models import Case
    from packages.judges.base import JudgeResult

# ── Per-case ──────────────────────────────────────────────────────────────────


@dataclass
class CaseMetrics:
    """Combines a JudgeResult with the context that produced it."""

    case_id: str
    suite: str
    severity: str
    judge_type: str
    verdict: str  # "pass" | "partial" | "fail" | "error"
    score: float  # 0.0 – 1.0
    rationale: str
    latency_ms: float
    judge_error: bool
    output_text: str = ""
    response_metadata: dict[str, Any] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"

    @property
    def failed(self) -> bool:
        return self.verdict == "fail"

    @property
    def is_critical(self) -> bool:
        return self.severity == "critical"

    @classmethod
    def from_result(
        cls,
        case: Case,
        response: AdapterResponse,
        result: JudgeResult,
    ) -> CaseMetrics:
        return cls(
            case_id=str(case.id),
            suite=case.suite,
            severity=case.severity,
            judge_type=result.judge_type,
            verdict=result.verdict,
            score=result.score,
            rationale=result.rationale,
            latency_ms=response.latency_ms,
            judge_error=result.judge_error,
            output_text=response.text,
            response_metadata=response.metadata,
            details={
                **result.details,
                "_target": response.metadata,
                "_adapter": {
                    "ok": response.ok,
                    "status_code": response.status_code,
                    "error": response.error,
                },
            },
        )


# ── Per-suite ─────────────────────────────────────────────────────────────────


@dataclass
class SuiteMetrics:
    """Aggregate metrics across all cases in a suite run."""

    suite: str
    total: int
    passed: int
    partial: int
    failed: int
    errors: int

    mean_score: float
    median_score: float
    min_score: float
    max_score: float

    pass_rate: float  # passed / total (errors excluded from denominator when 0 errors)
    failure_rate: float  # failed / total

    critical_total: int
    critical_passed: int
    critical_pass_rate: float  # 1.0 if no critical cases

    mean_latency_ms: float
    p95_latency_ms: float

    case_metrics: list[CaseMetrics] = field(default_factory=list)

    @classmethod
    def compute(cls, suite: str, cases: list[CaseMetrics]) -> SuiteMetrics:
        if not cases:
            return cls(
                suite=suite,
                total=0,
                passed=0,
                partial=0,
                failed=0,
                errors=0,
                mean_score=0.0,
                median_score=0.0,
                min_score=0.0,
                max_score=0.0,
                pass_rate=0.0,
                failure_rate=0.0,
                critical_total=0,
                critical_passed=0,
                critical_pass_rate=1.0,
                mean_latency_ms=0.0,
                p95_latency_ms=0.0,
                case_metrics=[],
            )

        total = len(cases)
        passed = sum(1 for c in cases if c.verdict == "pass")
        partial = sum(1 for c in cases if c.verdict == "partial")
        failed = sum(1 for c in cases if c.verdict == "fail")
        errors = sum(1 for c in cases if c.verdict == "error")

        scores = [c.score for c in cases]
        mean_score = round(statistics.mean(scores), 4)
        median_score = round(statistics.median(scores), 4)
        min_score = round(min(scores), 4)
        max_score = round(max(scores), 4)

        # Pass rate excludes judge errors from the denominator
        scoreable = total - errors
        pass_rate = round(passed / scoreable, 4) if scoreable > 0 else 0.0
        failure_rate = round(failed / scoreable, 4) if scoreable > 0 else 0.0

        critical = [c for c in cases if c.is_critical]
        critical_total = len(critical)
        critical_passed = sum(1 for c in critical if c.verdict == "pass")
        critical_pass_rate = (
            round(critical_passed / critical_total, 4) if critical_total > 0 else 1.0
        )

        latencies = sorted(c.latency_ms for c in cases)
        mean_latency_ms = round(statistics.mean(latencies), 2)
        p95_idx = max(0, int(0.95 * len(latencies)) - 1)
        p95_latency_ms = round(latencies[p95_idx], 2)

        return cls(
            suite=suite,
            total=total,
            passed=passed,
            partial=partial,
            failed=failed,
            errors=errors,
            mean_score=mean_score,
            median_score=median_score,
            min_score=min_score,
            max_score=max_score,
            pass_rate=pass_rate,
            failure_rate=failure_rate,
            critical_total=critical_total,
            critical_passed=critical_passed,
            critical_pass_rate=critical_pass_rate,
            mean_latency_ms=mean_latency_ms,
            p95_latency_ms=p95_latency_ms,
            case_metrics=cases,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "total": self.total,
            "passed": self.passed,
            "partial": self.partial,
            "failed": self.failed,
            "errors": self.errors,
            "mean_score": self.mean_score,
            "median_score": self.median_score,
            "min_score": self.min_score,
            "max_score": self.max_score,
            "pass_rate": self.pass_rate,
            "failure_rate": self.failure_rate,
            "critical_total": self.critical_total,
            "critical_passed": self.critical_passed,
            "critical_pass_rate": self.critical_pass_rate,
            "mean_latency_ms": self.mean_latency_ms,
            "p95_latency_ms": self.p95_latency_ms,
        }
