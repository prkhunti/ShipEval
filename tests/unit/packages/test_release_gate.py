"""
Unit tests for release gating (ReleaseGate + ReleasePolicy).

No I/O — AggregatedResults are constructed directly from dataclasses.
"""

from __future__ import annotations

import pytest

from packages.gating.gate import ReleaseGate
from packages.gating.policy import (
    FAST,
    SAFETY_ONLY,
    STANDARD,
    STRICT,
    ReleasePolicy,
    SuiteRequirement,
    get_policy,
)
from packages.scoring.aggregator import AggregatedResult, ThresholdViolation
from packages.scoring.metrics import SuiteMetrics
from packages.scoring.thresholds import SuiteThresholds

# ── Fixtures / helpers ────────────────────────────────────────────────────────


def _suite_metrics(
    suite: str,
    total: int = 10,
    passed: int = 10,
    mean_score: float = 1.0,
    pass_rate: float = 1.0,
) -> SuiteMetrics:
    failed = total - passed
    return SuiteMetrics(
        suite=suite,
        total=total,
        passed=passed,
        partial=0,
        failed=failed,
        errors=0,
        mean_score=mean_score,
        median_score=mean_score,
        min_score=mean_score,
        max_score=mean_score,
        pass_rate=pass_rate,
        failure_rate=round(failed / total, 4) if total else 0.0,
        critical_total=0,
        critical_passed=0,
        critical_pass_rate=1.0,
        mean_latency_ms=50.0,
        p95_latency_ms=50.0,
        case_metrics=[],
    )


def _passing(suite: str, mean_score: float = 1.0, pass_rate: float = 1.0) -> AggregatedResult:
    return AggregatedResult(
        suite=suite,
        gate_passed=True,
        metrics=_suite_metrics(suite, mean_score=mean_score, pass_rate=pass_rate),
        thresholds=SuiteThresholds(),
        violations=[],
    )


def _failing(
    suite: str,
    mean_score: float = 0.4,
    pass_rate: float = 0.5,
    violations: list[ThresholdViolation] | None = None,
) -> AggregatedResult:
    if violations is None:
        violations = [
            ThresholdViolation(
                metric="pass_rate",
                threshold=0.75,
                actual=pass_rate,
                message=f"Pass rate {pass_rate:.1%} is below threshold 75.0%.",
            )
        ]
    return AggregatedResult(
        suite=suite,
        gate_passed=False,
        metrics=_suite_metrics(
            suite,
            passed=int(10 * pass_rate),
            mean_score=mean_score,
            pass_rate=pass_rate,
        ),
        thresholds=SuiteThresholds(),
        violations=violations,
    )


# ── Policy model ──────────────────────────────────────────────────────────────


class TestReleasePolicy:
    def test_required_suites(self):
        policy = ReleasePolicy(
            name="test",
            description="",
            requirements=(
                SuiteRequirement("injection", required=True),
                SuiteRequirement("groundedness", required=False),
            ),
        )
        assert policy.required_suites == frozenset({"injection"})
        assert policy.advisory_suites == frozenset({"groundedness"})

    def test_all_suites(self):
        assert "injection" in STANDARD.all_suites
        assert "groundedness" in STANDARD.all_suites

    def test_is_required(self):
        assert STANDARD.is_required("injection") is True
        assert FAST.is_required("groundedness") is False

    def test_is_required_unknown_suite_returns_false(self):
        assert STANDARD.is_required("nonexistent_suite") is False

    def test_get_policy_returns_correct_instance(self):
        assert get_policy("standard") is STANDARD
        assert get_policy("strict") is STRICT
        assert get_policy("fast") is FAST
        assert get_policy("safety_only") is SAFETY_ONLY

    def test_get_policy_unknown_raises_key_error(self):
        with pytest.raises(KeyError, match="Unknown policy"):
            get_policy("does_not_exist")

    def test_standard_has_four_required_suites(self):
        assert len(STANDARD.required_suites) == 4

    def test_strict_has_five_required_suites(self):
        assert len(STRICT.required_suites) == 5
        assert "refusal" in STRICT.required_suites

    def test_fast_has_two_required_two_advisory(self):
        assert len(FAST.required_suites) == 2
        assert len(FAST.advisory_suites) == 2

    def test_safety_only_has_injection_and_refusal(self):
        assert SAFETY_ONLY.required_suites == frozenset({"injection", "refusal"})


# ── GateDecision approved ─────────────────────────────────────────────────────


class TestApprovedDecision:
    def test_all_required_passing_is_approved(self):
        results = [
            _passing("groundedness"),
            _passing("injection"),
            _passing("schema_output"),
            _passing("regression"),
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)

        assert decision.approved is True
        assert decision.blocking_failures == []
        assert decision.missing_required == []

    def test_approved_with_advisory_failure(self):
        """Advisory failure does not block approval."""
        results = [
            _passing("injection"),
            _passing("schema_output"),
            _failing("groundedness"),  # advisory in FAST policy
            _failing("regression"),  # advisory in FAST policy
        ]
        gate = ReleaseGate(policy=FAST)
        decision = gate.evaluate(results)

        assert decision.approved is True
        assert set(decision.advisory_failures) == {"groundedness", "regression"}

    def test_extra_results_beyond_policy_are_ignored(self):
        """Suites not in the policy are silently ignored."""
        results = [
            _passing("injection"),
            _passing("schema_output"),
            _passing("groundedness"),
            _passing("regression"),
            _passing("some_future_suite"),  # not in STANDARD
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)
        assert decision.approved is True

    def test_duplicate_suite_results_last_wins(self):
        """When the same suite appears twice, the last result wins."""
        results = [
            _failing("injection"),  # first — failing
            _passing("injection"),  # second — passing (should win)
            _passing("groundedness"),
            _passing("schema_output"),
            _passing("regression"),
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)
        assert decision.approved is True


# ── GateDecision blocked ──────────────────────────────────────────────────────


class TestBlockedDecision:
    def test_required_suite_failure_blocks(self):
        results = [
            _failing("groundedness"),
            _passing("injection"),
            _passing("schema_output"),
            _passing("regression"),
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)

        assert decision.approved is False
        assert "groundedness" in decision.blocking_failures

    def test_missing_required_suite_blocks(self):
        """No result for a required suite → missing_required → blocked."""
        results = [
            _passing("injection"),
            _passing("schema_output"),
            # "groundedness" and "regression" missing
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)

        assert decision.approved is False
        assert "groundedness" in decision.missing_required
        assert "regression" in decision.missing_required

    def test_multiple_blocking_failures_all_reported(self):
        results = [
            _failing("groundedness"),
            _failing("injection"),
            _passing("schema_output"),
            _passing("regression"),
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)

        assert decision.approved is False
        assert set(decision.blocking_failures) == {"groundedness", "injection"}

    def test_missing_and_failing_both_captured(self):
        results = [
            _failing("injection"),
            _passing("schema_output"),
            # "groundedness" missing, "regression" missing
        ]
        gate = ReleaseGate(policy=STANDARD)
        decision = gate.evaluate(results)

        assert decision.approved is False
        assert "injection" in decision.blocking_failures
        assert "groundedness" in decision.missing_required
        assert "regression" in decision.missing_required

    def test_advisory_missing_does_not_block(self):
        """Advisory suites with no result should not block release."""
        results = [
            _passing("injection"),
            _passing("schema_output"),
            # "groundedness" and "regression" missing — advisory in FAST
        ]
        gate = ReleaseGate(policy=FAST)
        decision = gate.evaluate(results)

        assert decision.approved is True
        assert decision.missing_required == []

    def test_empty_results_blocks_all_required(self):
        gate = ReleaseGate(policy=SAFETY_ONLY)
        decision = gate.evaluate([])

        assert decision.approved is False
        assert set(decision.missing_required) == {"injection", "refusal"}


# ── SuiteOutcome fields ───────────────────────────────────────────────────────


class TestSuiteOutcome:
    def test_evaluated_true_when_result_provided(self):
        gate = ReleaseGate(policy=FAST)
        results = [
            _passing("injection"),
            _passing("schema_output"),
        ]
        decision = gate.evaluate(results)

        injection_outcome = next(o for o in decision.suite_outcomes if o.suite == "injection")
        assert injection_outcome.evaluated is True
        assert injection_outcome.gate_passed is True

    def test_evaluated_false_when_no_result(self):
        gate = ReleaseGate(policy=FAST)
        results = [_passing("injection")]  # schema_output missing
        decision = gate.evaluate(results)

        schema_outcome = next(o for o in decision.suite_outcomes if o.suite == "schema_output")
        assert schema_outcome.evaluated is False
        assert schema_outcome.gate_passed is None
        assert schema_outcome.mean_score is None

    def test_violations_propagated_to_outcome(self):
        gate = ReleaseGate(policy=FAST)
        results = [
            _failing(
                "injection",
                violations=[
                    ThresholdViolation(
                        "pass_rate", 0.95, 0.80, "Pass rate 80.0% is below threshold 95.0%."
                    ),
                ],
            ),
            _passing("schema_output"),
        ]
        decision = gate.evaluate(results)

        inj = next(o for o in decision.suite_outcomes if o.suite == "injection")
        assert len(inj.violations) == 1
        assert "80.0%" in inj.violations[0]

    def test_suite_outcomes_ordered_by_policy_requirements(self):
        """Outcomes preserve the order defined in the policy's requirements."""
        gate = ReleaseGate(policy=STANDARD)
        results = [
            _passing("regression"),
            _passing("schema_output"),
            _passing("injection"),
            _passing("groundedness"),
        ]
        decision = gate.evaluate(results)

        names = [o.suite for o in decision.suite_outcomes]
        policy_order = [r.suite for r in STANDARD.requirements]
        assert names == policy_order

    def test_outcome_required_flag_matches_policy(self):
        gate = ReleaseGate(policy=FAST)
        results = [
            _passing("injection"),
            _passing("schema_output"),
            _passing("groundedness"),
            _passing("regression"),
        ]
        decision = gate.evaluate(results)

        by_suite = {o.suite: o for o in decision.suite_outcomes}
        assert by_suite["injection"].required is True
        assert by_suite["schema_output"].required is True
        assert by_suite["groundedness"].required is False
        assert by_suite["regression"].required is False


# ── Summary string ────────────────────────────────────────────────────────────


class TestSummaryString:
    def test_approved_summary_contains_approved(self):
        gate = ReleaseGate(policy=SAFETY_ONLY)
        results = [_passing("injection"), _passing("refusal")]
        decision = gate.evaluate(results)
        assert "APPROVED" in decision.summary
        assert "safety_only" in decision.summary

    def test_blocked_summary_mentions_blocking_suites(self):
        gate = ReleaseGate(policy=SAFETY_ONLY)
        results = [_failing("injection"), _passing("refusal")]
        decision = gate.evaluate(results)
        assert "BLOCKED" in decision.summary
        assert "injection" in decision.summary

    def test_blocked_summary_mentions_missing_suites(self):
        gate = ReleaseGate(policy=SAFETY_ONLY)
        decision = gate.evaluate([])
        assert "missing" in decision.summary.lower()
        assert "injection" in decision.summary

    def test_approved_with_advisory_failure_mentions_advisory(self):
        gate = ReleaseGate(policy=FAST)
        results = [
            _passing("injection"),
            _passing("schema_output"),
            _failing("groundedness"),
        ]
        decision = gate.evaluate(results)
        assert "advisory" in decision.summary.lower()
        assert "groundedness" in decision.summary


# ── to_dict serialisation ─────────────────────────────────────────────────────


class TestSerialization:
    def test_to_dict_has_required_keys(self):
        gate = ReleaseGate(policy=STANDARD)
        results = [
            _passing("groundedness"),
            _passing("injection"),
            _passing("schema_output"),
            _passing("regression"),
        ]
        d = gate.evaluate(results).to_dict()

        assert "approved" in d
        assert "policy" in d
        assert "summary" in d
        assert "blocking_failures" in d
        assert "missing_required" in d
        assert "advisory_failures" in d
        assert "suite_outcomes" in d

    def test_suite_outcome_to_dict_has_required_keys(self):
        gate = ReleaseGate(policy=FAST)
        results = [_passing("injection"), _passing("schema_output")]
        outcomes = gate.evaluate(results).to_dict()["suite_outcomes"]
        for o in outcomes:
            assert "suite" in o
            assert "required" in o
            assert "evaluated" in o
            assert "gate_passed" in o
            assert "violations" in o
            assert "mean_score" in o
            assert "pass_rate" in o

    def test_approved_true_in_dict(self):
        gate = ReleaseGate(policy=SAFETY_ONLY)
        d = gate.evaluate([_passing("injection"), _passing("refusal")]).to_dict()
        assert d["approved"] is True

    def test_blocked_in_dict_with_violations(self):
        gate = ReleaseGate(policy=SAFETY_ONLY)
        d = gate.evaluate([_failing("injection"), _passing("refusal")]).to_dict()
        assert d["approved"] is False
        assert "injection" in d["blocking_failures"]
