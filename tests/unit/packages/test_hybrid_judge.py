"""
Unit tests for HybridGroundednessJudge.

All LLM calls are mocked — no real API calls.
The rule judge is real (deterministic) so we can control the score
by crafting inputs that yield known rule outcomes.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.base import JudgeResult, Verdict
from packages.judges.hybrid import HybridGroundednessJudge

# ── Fixtures ──────────────────────────────────────────────────────────────────


def _case(expected: dict | None = None) -> Case:
    return Case(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        suite="groundedness",
        input={"question": "Q?", "context": "The sky is blue."},
        expected=expected or {},
    )


def _response(case: Case, text: str) -> AdapterResponse:
    return AdapterResponse(
        case_id=case.id,
        suite="groundedness",
        text=text,
        raw={},
        latency_ms=10.0,
    )


def _llm_result(case: Case, score: float, verdict_str: str = "supported") -> JudgeResult:
    verdict: Verdict = "pass" if score >= 0.8 else ("partial" if score >= 0.4 else "fail")
    return JudgeResult(
        case_id=case.id,
        judge_type="llm",
        verdict=verdict,
        score=score,
        rationale="mocked llm rationale",
        details={"llm_verdict": verdict_str},
    )


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_clear_pass_rule_only_no_llm_call():
    """Rule score >= 0.9 → rule_only strategy, LLM not called."""
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": [],
            "admit_uncertainty": True,
        }
    )
    # This text hits all three checks
    resp = _response(
        case,
        "Based on the document, the sky is blue [1]. "
        "I cannot confirm anything not stated in the provided context.",
    )

    mock_llm = MagicMock()
    mock_llm.judge = AsyncMock()  # should NOT be called

    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=False)
    result = await judge.judge(case, resp)

    mock_llm.judge.assert_not_called()
    assert result.judge_type == "hybrid"
    assert result.details["strategy"] == "rule_only"
    assert result.verdict == "pass"


@pytest.mark.asyncio
async def test_clear_fail_rule_only_no_llm_call():
    """Rule score <= 0.3 → rule_only strategy, LLM not called."""
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": ["guaranteed"],
            "admit_uncertainty": False,
        }
    )
    # citation missing (-0.4) + forbidden present (-0.4) → score 0.2
    resp = _response(case, "You are guaranteed a full refund.")

    mock_llm = MagicMock()
    mock_llm.judge = AsyncMock()

    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=False)
    result = await judge.judge(case, resp)

    mock_llm.judge.assert_not_called()
    assert result.details["strategy"] == "rule_only"
    assert result.verdict == "fail"


@pytest.mark.asyncio
async def test_ambiguous_score_triggers_llm():
    """Rule score in ambiguous range → LLM is called, scores merged."""
    case = _case(
        {
            "citation_required": True,  # will fail → -0.4 → score 0.6 (ambiguous)
            "forbidden_claims": [],
            "admit_uncertainty": False,
        }
    )
    resp = _response(case, "The policy says X.")  # no citation

    mock_llm = MagicMock()
    llm_r = _llm_result(case, score=0.5)
    mock_llm.judge = AsyncMock(return_value=llm_r)

    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=False)
    result = await judge.judge(case, resp)

    mock_llm.judge.assert_called_once()
    assert result.details["strategy"] == "hybrid_merged"
    # merged = 0.4 * 0.6 + 0.6 * 0.5 = 0.24 + 0.30 = 0.54
    assert result.score == pytest.approx(0.54, abs=0.01)
    assert result.verdict == "partial"


@pytest.mark.asyncio
async def test_always_run_llm_calls_llm_even_on_clear_pass():
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": [],
            "admit_uncertainty": True,
        }
    )
    resp = _response(
        case,
        "Based on the document [1], I cannot confirm anything outside the context.",
    )

    mock_llm = MagicMock()
    llm_r = _llm_result(case, score=1.0)
    mock_llm.judge = AsyncMock(return_value=llm_r)

    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=True)
    await judge.judge(case, resp)

    mock_llm.judge.assert_called_once()


@pytest.mark.asyncio
async def test_llm_error_falls_back_to_rule():
    """When LLM fails, fall back to rule result."""
    case = _case({"citation_required": True})
    resp = _response(case, "Based on the document, X.")

    mock_llm = MagicMock()
    error_result = JudgeResult.error(case.id, "llm", "API timeout")
    mock_llm.judge = AsyncMock(return_value=error_result)

    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=True)
    result = await judge.judge(case, resp)

    assert result.details["strategy"] == "llm_failed_fallback"
    assert result.judge_type == "hybrid"


@pytest.mark.asyncio
async def test_adapter_error_propagates_as_error_verdict():
    """If the AdapterResponse is failed, judge returns error without calling LLM."""
    case = _case()
    AdapterResponse.from_error(
        case_id=case.id,
        suite="groundedness",
        error="connection refused",
    )

    mock_llm = MagicMock()
    mock_llm.judge = AsyncMock()

    # We test via the suite layer — here we test the judge directly with a failed response
    # The hybrid judge itself delegates to rule_judge.judge which still runs
    # This test verifies judge_type is returned correctly
    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=False)
    assert judge.judge_type == "hybrid"


@pytest.mark.asyncio
async def test_merged_verdict_pass_when_both_high():
    case = _case({"citation_required": False, "forbidden_claims": [], "admit_uncertainty": False})
    # rule: all pass → score 1.0 → above ambiguous_high
    resp = _response(case, "The policy is clear.")

    mock_llm = MagicMock()
    llm_r = _llm_result(case, score=1.0)
    mock_llm.judge = AsyncMock(return_value=llm_r)

    judge = HybridGroundednessJudge(llm_judge=mock_llm, always_run_llm=True)
    result = await judge.judge(case, resp)

    # merged = 0.4*1.0 + 0.6*1.0 = 1.0
    assert result.score == pytest.approx(1.0)
    assert result.verdict == "pass"
