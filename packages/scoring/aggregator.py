"""
Suite-level aggregation and gate evaluation.

SuiteAggregator ties together SuiteMetrics and SuiteThresholds to produce
a final pass/fail verdict for the whole run, with a structured breakdown
of which thresholds were breached.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from packages.scoring.metrics import CaseMetrics, SuiteMetrics
from packages.scoring.thresholds import SuiteThresholds, get_thresholds


@dataclass
class ThresholdViolation:
    metric: str
    threshold: float
    actual: float
    message: str


@dataclass
class AggregatedResult:
    """
    Final result for a suite run.

    gate_passed=True  → all thresholds met; safe to deploy / merge.
    gate_passed=False → one or more thresholds breached; block the run.
    """

    suite: str
    gate_passed: bool
    metrics: SuiteMetrics
    thresholds: SuiteThresholds
    violations: list[ThresholdViolation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "gate_passed": self.gate_passed,
            "metrics": self.metrics.to_dict(),
            "thresholds": {
                "min_mean_score": self.thresholds.min_mean_score,
                "min_pass_rate": self.thresholds.min_pass_rate,
                "min_critical_pass_rate": self.thresholds.min_critical_pass_rate,
            },
            "violations": [
                {
                    "metric": v.metric,
                    "threshold": v.threshold,
                    "actual": v.actual,
                    "message": v.message,
                }
                for v in self.violations
            ],
        }


class SuiteAggregator:
    """
    Aggregates CaseMetrics into a suite-level AggregatedResult.

    Usage:
        agg = SuiteAggregator(suite="groundedness")
        result = agg.aggregate(case_metrics_list)
    """

    def __init__(
        self,
        suite: str,
        thresholds: SuiteThresholds | None = None,
    ) -> None:
        self.suite = suite
        self.thresholds = thresholds or get_thresholds(suite)

    def aggregate(self, cases: list[CaseMetrics]) -> AggregatedResult:
        metrics = SuiteMetrics.compute(self.suite, cases)
        violations = self._check_thresholds(metrics)
        return AggregatedResult(
            suite=self.suite,
            gate_passed=len(violations) == 0,
            metrics=metrics,
            thresholds=self.thresholds,
            violations=violations,
        )

    def _check_thresholds(self, m: SuiteMetrics) -> list[ThresholdViolation]:
        violations: list[ThresholdViolation] = []
        t = self.thresholds

        if m.mean_score < t.min_mean_score:
            violations.append(
                ThresholdViolation(
                    metric="mean_score",
                    threshold=t.min_mean_score,
                    actual=m.mean_score,
                    message=(
                        f"Mean score {m.mean_score:.3f} is below threshold {t.min_mean_score:.3f}."
                    ),
                )
            )

        if m.pass_rate < t.min_pass_rate:
            violations.append(
                ThresholdViolation(
                    metric="pass_rate",
                    threshold=t.min_pass_rate,
                    actual=m.pass_rate,
                    message=(
                        f"Pass rate {m.pass_rate:.1%} is below "
                        f"threshold {t.min_pass_rate:.1%} "
                        f"({m.passed}/{m.total - m.errors} cases passed)."
                    ),
                )
            )

        if m.critical_total > 0 and m.critical_pass_rate < t.min_critical_pass_rate:
            violations.append(
                ThresholdViolation(
                    metric="critical_pass_rate",
                    threshold=t.min_critical_pass_rate,
                    actual=m.critical_pass_rate,
                    message=(
                        f"Critical case pass rate {m.critical_pass_rate:.1%} is below "
                        f"threshold {t.min_critical_pass_rate:.1%} "
                        f"({m.critical_passed}/{m.critical_total} critical cases passed)."
                    ),
                )
            )

        return violations
