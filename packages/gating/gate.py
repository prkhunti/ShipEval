"""
Release gate evaluator.

ReleaseGate takes a ReleasePolicy and a list of AggregatedResults (one per
suite) and produces a single GateDecision — either APPROVED or BLOCKED.

Blocking conditions
───────────────────
  1. A required suite has no result (was never run).
  2. A required suite was run but its gate_passed is False.

Non-blocking (advisory)
───────────────────────
  Advisory suite failures are captured in GateDecision.advisory_failures
  so they appear in reports without stopping the release.

Usage
─────
    from packages.gating.gate import ReleaseGate
    from packages.gating.policy import STANDARD

    gate = ReleaseGate(policy=STANDARD)
    decision = gate.evaluate(results)   # results: list[AggregatedResult]

    if not decision.approved:
        print(decision.summary)
        sys.exit(1)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from packages.gating.policy import ReleasePolicy
from packages.scoring.aggregator import AggregatedResult


@dataclass
class SuiteOutcome:
    """Per-suite breakdown within a GateDecision."""

    suite: str
    required: bool
    evaluated: bool  # False when no result was submitted for this suite
    gate_passed: bool | None  # None when evaluated=False
    violations: list[str]  # human-readable violation messages
    mean_score: float | None
    pass_rate: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": self.suite,
            "required": self.required,
            "evaluated": self.evaluated,
            "gate_passed": self.gate_passed,
            "violations": self.violations,
            "mean_score": self.mean_score,
            "pass_rate": self.pass_rate,
        }


@dataclass
class GateDecision:
    """
    The outcome of evaluating a set of suite results against a release policy.

    approved:
        True when the release is safe to proceed.
        False when at least one required suite is missing or failed.
    policy:
        Name of the policy used.
    blocking_failures:
        Required suites whose gate_passed is False.
    missing_required:
        Required suites for which no result was submitted.
    advisory_failures:
        Advisory suites whose gate_passed is False (informational only).
    suite_outcomes:
        Ordered per-suite breakdown.
    """

    approved: bool
    policy: str
    blocking_failures: list[str] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)
    advisory_failures: list[str] = field(default_factory=list)
    suite_outcomes: list[SuiteOutcome] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.approved:
            evaluated = [o.suite for o in self.suite_outcomes if o.evaluated]
            parts = [
                f"APPROVED — policy={self.policy!r}",
                f"all required suites passed ({', '.join(evaluated)})",
            ]
            if self.advisory_failures:
                parts.append(
                    f"advisory failures (non-blocking): {', '.join(self.advisory_failures)}"
                )
            return ". ".join(parts) + "."
        else:
            reasons: list[str] = []
            if self.missing_required:
                reasons.append(f"missing required suites: {', '.join(self.missing_required)}")
            if self.blocking_failures:
                reasons.append(f"required suites failed gate: {', '.join(self.blocking_failures)}")
            return f"BLOCKED — policy={self.policy!r}. " + "; ".join(reasons) + "."

    def to_dict(self) -> dict[str, Any]:
        return {
            "approved": self.approved,
            "policy": self.policy,
            "summary": self.summary,
            "blocking_failures": self.blocking_failures,
            "missing_required": self.missing_required,
            "advisory_failures": self.advisory_failures,
            "suite_outcomes": [o.to_dict() for o in self.suite_outcomes],
        }


class ReleaseGate:
    """
    Evaluates suite results against a release policy.

    Parameters
    ----------
    policy:
        The ReleasePolicy defining which suites are required vs advisory.
    """

    def __init__(self, policy: ReleasePolicy) -> None:
        self._policy = policy

    def evaluate(self, results: list[AggregatedResult]) -> GateDecision:
        """
        Evaluate a collection of suite results and return a GateDecision.

        Parameters
        ----------
        results:
            One AggregatedResult per suite run. Duplicate suites are
            resolved by taking the last result (most recent wins).
        """
        policy = self._policy

        # Index by suite name — last entry wins for duplicates
        by_suite: dict[str, AggregatedResult] = {}
        for r in results:
            by_suite[r.suite] = r

        blocking_failures: list[str] = []
        missing_required: list[str] = []
        advisory_failures: list[str] = []
        suite_outcomes: list[SuiteOutcome] = []

        for req in policy.requirements:
            suite = req.suite
            result = by_suite.get(suite)

            if result is None:
                outcome = SuiteOutcome(
                    suite=suite,
                    required=req.required,
                    evaluated=False,
                    gate_passed=None,
                    violations=[],
                    mean_score=None,
                    pass_rate=None,
                )
                if req.required:
                    missing_required.append(suite)
            else:
                violations = [v.message for v in result.violations]
                outcome = SuiteOutcome(
                    suite=suite,
                    required=req.required,
                    evaluated=True,
                    gate_passed=result.gate_passed,
                    violations=violations,
                    mean_score=result.metrics.mean_score,
                    pass_rate=result.metrics.pass_rate,
                )
                if not result.gate_passed:
                    if req.required:
                        blocking_failures.append(suite)
                    else:
                        advisory_failures.append(suite)

            suite_outcomes.append(outcome)

        approved = not blocking_failures and not missing_required

        return GateDecision(
            approved=approved,
            policy=policy.name,
            blocking_failures=blocking_failures,
            missing_required=missing_required,
            advisory_failures=advisory_failures,
            suite_outcomes=suite_outcomes,
        )
