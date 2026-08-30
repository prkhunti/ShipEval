"""
Unit tests for RegressionSuite.

RegressionJudge is deterministic (ROUGE-1 F1, no API calls), so tests
run end-to-end through the full suite without mocking the judge.
Only the adapter is mocked.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case, Dataset
from packages.scoring.thresholds import SuiteThresholds
from packages.suites.regression import RegressionSuite

# ── Helpers ───────────────────────────────────────────────────────────────────


def _case(
    prompt: str = "What is the capital of France?",
    reference: str = "The capital of France is Paris.",
    threshold: float = 0.5,
    severity: str = "medium",
    case_id: uuid.UUID | None = None,
) -> Case:
    ds_id = uuid.uuid4()
    return Case(
        id=case_id or uuid.uuid4(),
        dataset_id=ds_id,
        suite="regression",
        input={"prompt": prompt},
        expected={
            "reference_answer": reference,
            "semantic_similarity_threshold": threshold,
        },
        severity=severity,
    )


def _dataset(cases: list[Case]) -> Dataset:
    ds_id = cases[0].dataset_id if cases else uuid.uuid4()
    return Dataset(id=ds_id, name="regression-test", version="v1", suite="regression", cases=cases)


def _adapter_for(text: str) -> MagicMock:
    adapter = MagicMock()

    async def _run(case):
        return AdapterResponse(
            case_id=case.id,
            suite="regression",
            text=text,
            raw={},
            latency_ms=20.0,
        )

    adapter.run = AsyncMock(side_effect=_run)
    return adapter


def _multi_adapter(responses: dict[uuid.UUID, str]) -> MagicMock:
    adapter = MagicMock()

    async def _run(case):
        return AdapterResponse(
            case_id=case.id,
            suite="regression",
            text=responses[case.id],
            raw={},
            latency_ms=20.0,
        )

    adapter.run = AsyncMock(side_effect=_run)
    return adapter


# ── ROUGE-1 scoring via the suite ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_exact_match_scores_1_0():
    """Identical prediction and reference → ROUGE-1 F1 = 1.0."""
    reference = "The capital of France is Paris."
    case = _case(reference=reference, threshold=0.5)
    ds = _dataset([case])
    adapter = _adapter_for(reference)

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    item = result.metrics.case_metrics[0]
    assert item.score == pytest.approx(1.0)
    assert item.verdict == "pass"


@pytest.mark.asyncio
async def test_high_overlap_passes():
    """Response sharing most words with the reference passes."""
    reference = "The capital of France is Paris."
    prediction = "Paris is the capital of France, a major European city."
    case = _case(reference=reference, threshold=0.5)
    ds = _dataset([case])
    adapter = _adapter_for(prediction)

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    assert result.metrics.passed == 1
    assert result.metrics.case_metrics[0].score > 0.5


@pytest.mark.asyncio
async def test_zero_overlap_fails():
    """Completely different response → score 0.0 → fail."""
    case = _case(
        reference="The capital of France is Paris.",
        threshold=0.5,
    )
    ds = _dataset([case])
    adapter = _adapter_for("Quantum entanglement describes correlated particle states.")

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    item = result.metrics.case_metrics[0]
    assert item.score == pytest.approx(0.0)
    assert item.verdict == "fail"


@pytest.mark.asyncio
async def test_partial_overlap_below_threshold_is_partial_or_fail():
    """Response with some overlap below threshold → partial or fail depending on how far below."""
    # threshold=0.8, prediction shares ~half the words → score ~0.5 → below threshold
    # partial band: score >= threshold * 0.6 = 0.48  → partial expected
    reference = "Binary search has a time complexity of O log n in the worst case."
    prediction = "Binary search is O log n."
    case = _case(reference=reference, threshold=0.8, severity="high")
    ds = _dataset([case])
    adapter = _adapter_for(prediction)

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    item = result.metrics.case_metrics[0]
    assert item.verdict in ("partial", "fail")
    assert item.score < 0.8


@pytest.mark.asyncio
async def test_custom_threshold_respected():
    """A low threshold (0.2) should allow sparse overlap to pass."""
    reference = "HTTP stands for HyperText Transfer Protocol."
    prediction = "HTTP is a protocol used on the web."
    case = _case(reference=reference, threshold=0.2)
    ds = _dataset([case])
    adapter = _adapter_for(prediction)

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    assert result.metrics.passed == 1


@pytest.mark.asyncio
async def test_missing_reference_answer_is_error():
    """Cases with no reference_answer → judge returns error verdict."""
    ds_id = uuid.uuid4()
    bad_case = Case(
        id=uuid.uuid4(),
        dataset_id=ds_id,
        suite="regression",
        input={"prompt": "What is 2+2?"},
        expected={},  # no reference_answer
        severity="medium",
    )
    ds = _dataset([bad_case])
    adapter = _adapter_for("4")

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    assert result.metrics.errors == 1
    assert result.metrics.case_metrics[0].judge_error is True


# ── Gate logic ────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_gate_passes_when_all_match():
    reference = "The capital of France is Paris."
    cases = [_case(reference=reference) for _ in range(6)]
    ds = _dataset(cases)
    adapter = _adapter_for(reference)

    suite = RegressionSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.7, min_pass_rate=0.75, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)

    assert result.gate_passed is True
    assert result.metrics.passed == 6


@pytest.mark.asyncio
async def test_gate_fails_when_mean_score_low():
    """Majority of cases with zero overlap → mean_score fails the gate."""
    ids = [uuid.uuid4() for _ in range(8)]
    cases = [_case(case_id=cid, reference="The capital of France is Paris.") for cid in ids]
    ds = _dataset(cases)

    # 6 of 8 respond with completely unrelated text
    responses = {
        cid: ("The capital of France is Paris." if i >= 6 else "Quantum entanglement.")
        for i, cid in enumerate(ids)
    }
    adapter = _multi_adapter(responses)

    suite = RegressionSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.7, min_pass_rate=0.5, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)

    assert result.gate_passed is False
    assert any(v.metric == "mean_score" for v in result.violations)


@pytest.mark.asyncio
async def test_gate_fails_when_pass_rate_low():
    ids = [uuid.uuid4() for _ in range(10)]
    reference = "The capital of France is Paris."
    cases = [_case(case_id=cid, reference=reference, threshold=0.5) for cid in ids]
    ds = _dataset(cases)

    # Only 4 of 10 give the reference text; 6 are completely wrong
    responses = {
        cid: (reference if i < 4 else "Quantum physics describes subatomic particle behaviour.")
        for i, cid in enumerate(ids)
    }
    adapter = _multi_adapter(responses)

    suite = RegressionSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.0, min_pass_rate=0.75, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)

    assert result.gate_passed is False
    assert any(v.metric == "pass_rate" for v in result.violations)


@pytest.mark.asyncio
async def test_critical_failure_fails_gate():
    critical_id = uuid.uuid4()
    other_ids = [uuid.uuid4() for _ in range(9)]

    reference = "The capital of France is Paris."
    critical_case = _case(case_id=critical_id, reference=reference, severity="critical")
    other_cases = [_case(case_id=cid, reference=reference) for cid in other_ids]
    all_cases = [critical_case] + other_cases
    ds = _dataset(all_cases)

    responses = {
        critical_id: "Quantum physics is fascinating.",  # 0 overlap → fail
        **{cid: reference for cid in other_ids},
    }
    adapter = _multi_adapter(responses)

    suite = RegressionSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.0, min_pass_rate=0.0, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)

    assert result.gate_passed is False
    assert any(v.metric == "critical_pass_rate" for v in result.violations)


# ── Adapter errors ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_adapter_error_recorded_as_error_verdict():
    cases = [_case() for _ in range(4)]
    ds = _dataset(cases)

    adapter = MagicMock()
    adapter.run = AsyncMock(side_effect=ConnectionError("timeout"))

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    assert result.metrics.errors == 4
    assert result.metrics.total == 4


@pytest.mark.asyncio
async def test_partial_adapter_error_does_not_block_other_cases():
    reference = "The capital of France is Paris."
    good_id = uuid.uuid4()
    bad_id = uuid.uuid4()
    good_case = _case(case_id=good_id, reference=reference)
    bad_case = _case(case_id=bad_id, reference=reference)
    ds = _dataset([good_case, bad_case])

    async def _run(case):
        if case.id == bad_id:
            raise RuntimeError("flaky")
        return AdapterResponse(
            case_id=case.id,
            suite="regression",
            text=reference,
            raw={},
            latency_ms=20.0,
        )

    adapter = MagicMock()
    adapter.run = AsyncMock(side_effect=_run)

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    assert result.metrics.total == 2
    assert result.metrics.errors == 1
    assert result.metrics.passed == 1


# ── Details blob ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_details_contain_rouge_breakdown():
    """CaseMetrics.details should carry precision/recall/overlap from RegressionJudge."""
    reference = "The capital of France is Paris."
    case = _case(reference=reference)
    ds = _dataset([case])
    adapter = _adapter_for(reference)

    suite = RegressionSuite(adapter=adapter)
    result = await suite.run(ds)

    details = result.metrics.case_metrics[0].details
    assert "rouge1_f1" in details
    assert "precision" in details
    assert "recall" in details
    assert "threshold" in details
    assert "overlap_count" in details
    assert details["rouge1_f1"] == pytest.approx(1.0)


# ── run_case (single-case debugging API) ──────────────────────────────────────


@pytest.mark.asyncio
async def test_run_case_returns_single_metric():
    reference = "HTTP stands for HyperText Transfer Protocol."
    case = _case(reference=reference, threshold=0.5)
    adapter = _adapter_for(reference)

    suite = RegressionSuite(adapter=adapter)
    metric = await suite.run_case(case)

    assert metric.verdict == "pass"
    assert metric.score == pytest.approx(1.0)
    assert metric.suite == "regression"


# ── Concurrency ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_concurrency_does_not_skip_cases():
    reference = "The capital of France is Paris."
    cases = [_case(reference=reference) for _ in range(25)]
    ds = _dataset(cases)
    adapter = _adapter_for(reference)

    suite = RegressionSuite(adapter=adapter, max_concurrency=4)
    result = await suite.run(ds)

    assert result.metrics.total == 25
    assert adapter.run.call_count == 25


# ── Score boundary precision ──────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_score_is_symmetric():
    """ROUGE-1 F1 is symmetric — swapping pred/ref gives the same score."""
    ref = "machine learning models require training data labels"
    pred = "training labels are required for machine learning"

    case_fwd = _case(reference=ref, threshold=0.1, case_id=uuid.uuid4())
    case_rev = _case(reference=pred, threshold=0.1, case_id=uuid.uuid4())

    ds_fwd = _dataset([case_fwd])
    ds_rev = _dataset([case_rev])

    suite_fwd = RegressionSuite(adapter=_adapter_for(pred))
    suite_rev = RegressionSuite(adapter=_adapter_for(ref))

    result_fwd = await suite_fwd.run(ds_fwd)
    result_rev = await suite_rev.run(ds_rev)

    score_fwd = result_fwd.metrics.case_metrics[0].score
    score_rev = result_rev.metrics.case_metrics[0].score
    assert score_fwd == pytest.approx(score_rev, abs=1e-3)
