"""
Unit tests for the scoring layer (metrics, aggregator, thresholds).
No I/O — all inputs are constructed in memory.
"""

from __future__ import annotations

import uuid

import pytest

from packages.scoring.aggregator import SuiteAggregator
from packages.scoring.metrics import CaseMetrics, SuiteMetrics
from packages.scoring.thresholds import SuiteThresholds, get_thresholds

# ── Helpers ───────────────────────────────────────────────────────────────────


def _metric(
    verdict: str = "pass",
    score: float = 1.0,
    severity: str = "medium",
    latency_ms: float = 100.0,
) -> CaseMetrics:
    return CaseMetrics(
        case_id=str(uuid.uuid4()),
        suite="groundedness",
        severity=severity,
        judge_type="rule_based",
        verdict=verdict,
        score=score,
        rationale="test",
        latency_ms=latency_ms,
        judge_error=(verdict == "error"),
    )


# ── SuiteMetrics ──────────────────────────────────────────────────────────────


class TestSuiteMetrics:
    def test_empty_dataset(self):
        m = SuiteMetrics.compute("groundedness", [])
        assert m.total == 0
        assert m.pass_rate == 0.0
        assert m.critical_pass_rate == 1.0

    def test_all_pass(self):
        cases = [_metric("pass", 1.0) for _ in range(5)]
        m = SuiteMetrics.compute("groundedness", cases)
        assert m.total == 5
        assert m.passed == 5
        assert m.pass_rate == 1.0
        assert m.mean_score == 1.0

    def test_mixed_verdicts(self):
        cases = [
            _metric("pass", 1.0),
            _metric("pass", 0.9),
            _metric("partial", 0.5),
            _metric("fail", 0.2),
            _metric("fail", 0.0),
        ]
        m = SuiteMetrics.compute("groundedness", cases)
        assert m.total == 5
        assert m.passed == 2
        assert m.partial == 1
        assert m.failed == 2
        assert m.errors == 0
        assert m.pass_rate == pytest.approx(2 / 5)
        assert m.failure_rate == pytest.approx(2 / 5)

    def test_errors_excluded_from_pass_rate_denominator(self):
        cases = [
            _metric("pass", 1.0),
            _metric("pass", 1.0),
            _metric("error", 0.0),  # judge error
        ]
        m = SuiteMetrics.compute("groundedness", cases)
        # 2 passed out of 2 scoreable (error excluded)
        assert m.pass_rate == pytest.approx(1.0)
        assert m.errors == 1

    def test_critical_pass_rate(self):
        cases = [
            _metric("pass", 1.0, severity="critical"),
            _metric("fail", 0.0, severity="critical"),
            _metric("pass", 1.0, severity="medium"),
        ]
        m = SuiteMetrics.compute("groundedness", cases)
        assert m.critical_total == 2
        assert m.critical_passed == 1
        assert m.critical_pass_rate == pytest.approx(0.5)

    def test_no_critical_cases_pass_rate_is_one(self):
        cases = [_metric("fail", 0.0, severity="medium")]
        m = SuiteMetrics.compute("groundedness", cases)
        assert m.critical_total == 0
        assert m.critical_pass_rate == 1.0

    def test_latency_stats(self):
        cases = [
            _metric(latency_ms=100),
            _metric(latency_ms=200),
            _metric(latency_ms=300),
        ]
        m = SuiteMetrics.compute("groundedness", cases)
        assert m.mean_latency_ms == pytest.approx(200.0)
        # p95 of 3 items → index max(0, int(0.95*3)-1) = max(0,1) = 1 → 200ms (sorted)
        assert m.p95_latency_ms == pytest.approx(200.0)

    def test_to_dict_has_expected_keys(self):
        cases = [_metric()]
        m = SuiteMetrics.compute("groundedness", cases)
        d = m.to_dict()
        for key in (
            "suite",
            "total",
            "passed",
            "mean_score",
            "pass_rate",
            "critical_pass_rate",
            "mean_latency_ms",
        ):
            assert key in d


# ── SuiteAggregator ───────────────────────────────────────────────────────────


class TestSuiteAggregator:
    def test_all_thresholds_met_gate_passes(self):
        agg = SuiteAggregator(
            "groundedness",
            SuiteThresholds(min_mean_score=0.7, min_pass_rate=0.8, min_critical_pass_rate=1.0),
        )
        cases = [_metric("pass", 1.0) for _ in range(10)]
        result = agg.aggregate(cases)
        assert result.gate_passed is True
        assert result.violations == []

    def test_low_pass_rate_fails_gate(self):
        agg = SuiteAggregator(
            "groundedness",
            SuiteThresholds(min_mean_score=0.0, min_pass_rate=0.9, min_critical_pass_rate=1.0),
        )
        # 5/10 pass → pass_rate=0.5, below 0.9
        cases = [_metric("pass", 1.0)] * 5 + [_metric("fail", 0.0)] * 5
        result = agg.aggregate(cases)
        assert result.gate_passed is False
        metrics = [v.metric for v in result.violations]
        assert "pass_rate" in metrics

    def test_critical_failure_fails_gate(self):
        agg = SuiteAggregator(
            "groundedness",
            SuiteThresholds(min_mean_score=0.0, min_pass_rate=0.0, min_critical_pass_rate=1.0),
        )
        cases = [
            _metric("fail", 0.0, severity="critical"),
            _metric("pass", 1.0, severity="medium"),
        ]
        result = agg.aggregate(cases)
        assert result.gate_passed is False
        assert any(v.metric == "critical_pass_rate" for v in result.violations)

    def test_mean_score_below_threshold_fails_gate(self):
        agg = SuiteAggregator(
            "groundedness",
            SuiteThresholds(min_mean_score=0.8, min_pass_rate=0.0, min_critical_pass_rate=1.0),
        )
        cases = [_metric("partial", 0.5) for _ in range(5)]
        result = agg.aggregate(cases)
        assert result.gate_passed is False
        assert any(v.metric == "mean_score" for v in result.violations)

    def test_to_dict_has_violations(self):
        agg = SuiteAggregator(
            "groundedness",
            SuiteThresholds(min_mean_score=0.99, min_pass_rate=0.0, min_critical_pass_rate=1.0),
        )
        cases = [_metric("pass", 0.5)]
        result = agg.aggregate(cases)
        d = result.to_dict()
        assert len(d["violations"]) > 0
        v = d["violations"][0]
        assert "metric" in v and "threshold" in v and "actual" in v


# ── Thresholds ────────────────────────────────────────────────────────────────


class TestThresholds:
    def test_known_suite_returns_specific_thresholds(self):
        t = get_thresholds("injection")
        assert t.min_pass_rate >= 0.9  # injection is strict

    def test_unknown_suite_returns_fallback(self):
        t = get_thresholds("nonexistent_suite")
        assert isinstance(t, SuiteThresholds)

    def test_groundedness_thresholds(self):
        t = get_thresholds("groundedness")
        assert t.min_critical_pass_rate == 1.0


# ── CaseMetrics ───────────────────────────────────────────────────────────────


class TestCaseMetrics:
    def test_passed_property(self):
        m = _metric("pass")
        assert m.passed is True
        assert m.failed is False

    def test_failed_property(self):
        m = _metric("fail")
        assert m.failed is True
        assert m.passed is False

    def test_is_critical(self):
        assert _metric(severity="critical").is_critical is True
        assert _metric(severity="medium").is_critical is False
