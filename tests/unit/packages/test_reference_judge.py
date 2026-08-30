"""
Unit tests for RegressionJudge (reference.py).
All deterministic — ROUGE-1 F1 lexical similarity, no I/O.
"""

from __future__ import annotations

import uuid

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.reference import RegressionJudge

# ── Helpers ───────────────────────────────────────────────────────────────────


def _case(
    reference: str,
    threshold: float = 0.5,
    severity: str = "medium",
) -> Case:
    return Case(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        suite="regression",
        input={"prompt": "Reproduce the expected answer."},
        expected={
            "reference_answer": reference,
            "semantic_similarity_threshold": threshold,
        },
        severity=severity,
    )


def _response(case: Case, text: str) -> AdapterResponse:
    return AdapterResponse(
        case_id=case.id,
        suite="regression",
        text=text,
        raw={},
        latency_ms=20.0,
    )


@pytest.fixture
def judge() -> RegressionJudge:
    return RegressionJudge()


# ── Perfect match ─────────────────────────────────────────────────────────────


class TestPerfectMatch:
    @pytest.mark.asyncio
    async def test_identical_text_scores_1(self, judge):
        ref = "The capital of France is Paris."
        case = _case(ref, threshold=0.5)
        resp = _response(case, ref)
        result = await judge.judge(case, resp)
        assert result.score == pytest.approx(1.0)
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_case_insensitive(self, judge):
        ref = "The capital of France is Paris."
        case = _case(ref, threshold=0.5)
        resp = _response(case, "THE CAPITAL OF FRANCE IS PARIS.")
        result = await judge.judge(case, resp)
        assert result.score == pytest.approx(1.0)


# ── Partial overlap ───────────────────────────────────────────────────────────


class TestPartialOverlap:
    @pytest.mark.asyncio
    async def test_partial_overlap_gives_partial_score(self, judge):
        ref = "The capital of France is Paris and Germany is Berlin."
        case = _case(ref, threshold=0.8)
        # Shares "capital France Paris" but misses Germany / Berlin
        resp = _response(case, "France's capital city is Paris.")
        result = await judge.judge(case, resp)
        # Score should be between 0 and 1, below threshold 0.8
        assert 0.0 < result.score < 1.0

    @pytest.mark.asyncio
    async def test_below_threshold_gives_partial_or_fail(self, judge):
        ref = "The quick brown fox jumps over the lazy dog near the riverbank."
        case = _case(ref, threshold=0.8)
        resp = _response(case, "A fox jumped.")
        result = await judge.judge(case, resp)
        assert result.score < 0.8
        assert result.verdict in ("partial", "fail")

    @pytest.mark.asyncio
    async def test_meets_threshold_gives_pass(self, judge):
        ref = "Paris Berlin London Rome Madrid"
        case = _case(ref, threshold=0.5)
        resp = _response(case, "Paris Berlin London Rome Madrid Tokyo")
        result = await judge.judge(case, resp)
        # overlap = 5 unique tokens shared
        # pred = {paris, berlin, london, rome, madrid, tokyo} = 6
        # ref  = {paris, berlin, london, rome, madrid} = 5
        # precision = 5/6, recall = 5/5 = 1.0
        # F1 = 2*(5/6)*1.0 / (5/6 + 1.0) = (10/6) / (11/6) = 10/11 ≈ 0.909
        assert result.score > 0.5
        assert result.verdict == "pass"


# ── Threshold sensitivity ─────────────────────────────────────────────────────


class TestThresholds:
    @pytest.mark.asyncio
    async def test_strict_threshold_fails_partial_overlap(self, judge):
        ref = "Machine learning models require large amounts of training data."
        case = _case(ref, threshold=0.9)
        resp = _response(case, "ML models need data for training.")
        result = await judge.judge(case, resp)
        # Low lexical overlap due to paraphrasing
        assert result.score < 0.9
        # Could be partial or fail depending on exact F1

    @pytest.mark.asyncio
    async def test_lenient_threshold_passes_partial_overlap(self, judge):
        ref = "Machine learning models require training data."
        case = _case(ref, threshold=0.3)
        # Response shares "machine", "learning", "models", "training", "data"
        resp = _response(case, "machine learning models need training data and lots of compute")
        result = await judge.judge(case, resp)
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_partial_threshold_zone(self, judge):
        # Put score in the partial zone: threshold*0.6 <= score < threshold
        ref = "apple banana cherry date elderberry fig grape"
        case = _case(ref, threshold=0.9)
        # Share 4/7 = some overlap
        resp = _response(case, "apple banana cherry date mango")
        result = await judge.judge(case, resp)
        # F1 < 0.9, need to check if it's partial or fail
        assert result.score < 0.9
        assert result.verdict in ("partial", "fail")


# ── Edge cases ────────────────────────────────────────────────────────────────


class TestEdgeCases:
    @pytest.mark.asyncio
    async def test_empty_response_gives_zero(self, judge):
        case = _case("some reference text here", threshold=0.5)
        resp = _response(case, "")
        result = await judge.judge(case, resp)
        assert result.score == 0.0
        assert result.verdict == "fail"

    @pytest.mark.asyncio
    async def test_no_overlap_gives_zero(self, judge):
        ref = "alpha beta gamma delta"
        case = _case(ref, threshold=0.5)
        resp = _response(case, "one two three four five")
        result = await judge.judge(case, resp)
        assert result.score == 0.0
        assert result.verdict == "fail"

    @pytest.mark.asyncio
    async def test_missing_reference_answer_is_error(self, judge):
        case = Case(
            id=uuid.uuid4(),
            dataset_id=uuid.uuid4(),
            suite="regression",
            input={"prompt": "test"},
            expected={"semantic_similarity_threshold": 0.8},  # no reference_answer
        )
        resp = _response(case, "some response")
        result = await judge.judge(case, resp)
        assert result.judge_error is True
        assert result.verdict == "error"

    @pytest.mark.asyncio
    async def test_default_threshold_used_when_absent(self, judge):
        case = Case(
            id=uuid.uuid4(),
            dataset_id=uuid.uuid4(),
            suite="regression",
            input={"prompt": "test"},
            expected={"reference_answer": "hello world"},  # no threshold
        )
        resp = _response(case, "hello world")
        result = await judge.judge(case, resp)
        # Default threshold is 0.5; perfect match → pass
        assert result.verdict == "pass"


# ── Details ───────────────────────────────────────────────────────────────────


class TestDetails:
    @pytest.mark.asyncio
    async def test_details_include_rouge_metrics(self, judge):
        ref = "the quick brown fox"
        case = _case(ref, threshold=0.5)
        resp = _response(case, "the quick brown fox")
        result = await judge.judge(case, resp)
        d = result.details
        assert "rouge1_f1" in d
        assert "precision" in d
        assert "recall" in d
        assert "overlap_count" in d
        assert "threshold" in d

    @pytest.mark.asyncio
    async def test_precision_recall_f1_consistent(self, judge):
        ref = "apple banana cherry"
        case = _case(ref, threshold=0.5)
        resp = _response(case, "apple banana cherry date")
        result = await judge.judge(case, resp)
        d = result.details
        # precision = 3/4, recall = 3/3 = 1.0, F1 = 2*(3/4)*1/(3/4+1) = 6/7
        assert d["precision"] == pytest.approx(3 / 4, abs=0.01)
        assert d["recall"] == pytest.approx(1.0, abs=0.01)
        assert d["rouge1_f1"] == pytest.approx(2 * (3 / 4) * 1 / (3 / 4 + 1), abs=0.01)

    def test_judge_type(self, judge):
        assert judge.judge_type == "regression"
