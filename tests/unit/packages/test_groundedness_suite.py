"""
Unit tests for GroundednessSuite.

All external I/O (adapter HTTP calls, LLM API) is mocked.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case, Dataset
from packages.judges.base import JudgeResult
from packages.scoring.thresholds import SuiteThresholds
from packages.suites.groundedness import GroundednessSuite

# ── Helpers ───────────────────────────────────────────────────────────────────


def _dataset(n: int = 3, severity: str = "medium") -> Dataset:
    ds_id = uuid.uuid4()
    cases = [
        Case(
            id=uuid.uuid4(),
            dataset_id=ds_id,
            suite="groundedness",
            input={"question": f"Q{i}", "context": f"C{i}"},
            expected={"citation_required": False},
            severity=severity,
        )
        for i in range(n)
    ]
    return Dataset(id=ds_id, name="test-ds", version="v1", suite="groundedness", cases=cases)


def _mock_adapter(text: str = "Based on the document, yes.") -> MagicMock:
    adapter = MagicMock()

    async def _run(case):
        return AdapterResponse(
            case_id=case.id,
            suite="groundedness",
            text=text,
            raw={},
            latency_ms=50.0,
        )

    adapter.run = AsyncMock(side_effect=_run)
    return adapter


def _mock_judge(score: float = 1.0, verdict: str = "pass") -> MagicMock:
    judge = MagicMock()
    judge.judge_type = "rule_based"

    async def _judge(case, response):
        return JudgeResult(
            case_id=case.id,
            judge_type="rule_based",
            verdict=verdict,
            score=score,
            rationale="mocked",
            details={},
        )

    judge.judge = AsyncMock(side_effect=_judge)
    return judge


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_all_cases_evaluated():
    ds = _dataset(n=5)
    adapter = _mock_adapter()
    judge = _mock_judge(score=1.0, verdict="pass")

    suite = GroundednessSuite(adapter=adapter, judge_mode="rule")
    suite._judge = judge  # inject mock judge

    result = await suite.run(ds)

    assert result.metrics.total == 5
    assert judge.judge.call_count == 5


@pytest.mark.asyncio
async def test_gate_passes_when_all_pass():
    ds = _dataset(n=4)
    adapter = _mock_adapter()
    judge = _mock_judge(score=1.0, verdict="pass")

    suite = GroundednessSuite(
        adapter=adapter,
        judge_mode="rule",
        thresholds=SuiteThresholds(
            min_mean_score=0.7, min_pass_rate=0.8, min_critical_pass_rate=1.0
        ),
    )
    suite._judge = judge

    result = await suite.run(ds)

    assert result.gate_passed is True
    assert result.metrics.passed == 4


@pytest.mark.asyncio
async def test_gate_fails_when_pass_rate_low():
    ds = _dataset(n=5)
    adapter = _mock_adapter()
    judge = _mock_judge(score=0.0, verdict="fail")

    suite = GroundednessSuite(
        adapter=adapter,
        judge_mode="rule",
        thresholds=SuiteThresholds(
            min_mean_score=0.0, min_pass_rate=0.8, min_critical_pass_rate=1.0
        ),
    )
    suite._judge = judge

    result = await suite.run(ds)

    assert result.gate_passed is False
    assert any(v.metric == "pass_rate" for v in result.violations)


@pytest.mark.asyncio
async def test_critical_case_failure_fails_gate():
    ds = _dataset(n=3, severity="critical")
    adapter = _mock_adapter()
    judge = _mock_judge(score=0.0, verdict="fail")

    suite = GroundednessSuite(
        adapter=adapter,
        judge_mode="rule",
        thresholds=SuiteThresholds(
            min_mean_score=0.0, min_pass_rate=0.0, min_critical_pass_rate=1.0
        ),
    )
    suite._judge = judge

    result = await suite.run(ds)

    assert result.gate_passed is False
    assert any(v.metric == "critical_pass_rate" for v in result.violations)


@pytest.mark.asyncio
async def test_adapter_error_recorded_as_error_verdict():
    ds = _dataset(n=2)

    adapter = MagicMock()
    adapter.run = AsyncMock(side_effect=RuntimeError("connection refused"))

    suite = GroundednessSuite(adapter=adapter, judge_mode="rule")
    result = await suite.run(ds)

    assert result.metrics.errors == 2
    assert result.metrics.total == 2


@pytest.mark.asyncio
async def test_run_case_returns_single_metric():
    ds = _dataset(n=1)
    case = ds.cases[0]
    adapter = _mock_adapter()
    judge = _mock_judge(score=0.8, verdict="pass")

    suite = GroundednessSuite(adapter=adapter, judge_mode="rule")
    suite._judge = judge

    metric = await suite.run_case(case)
    assert metric.verdict == "pass"
    assert metric.score == pytest.approx(0.8)


@pytest.mark.asyncio
async def test_concurrency_does_not_skip_cases():
    """All 20 cases are evaluated even with low concurrency."""
    ds = _dataset(n=20)
    adapter = _mock_adapter()
    judge = _mock_judge()

    suite = GroundednessSuite(adapter=adapter, judge_mode="rule", max_concurrency=3)
    suite._judge = judge

    result = await suite.run(ds)
    assert result.metrics.total == 20
    assert judge.judge.call_count == 20
