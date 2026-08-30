"""
Unit tests for GroundednessRuleJudge.
No network calls, no LLM — pure deterministic checks.
"""

from __future__ import annotations

import uuid

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.rule_based import GroundednessRuleJudge

# ── Fixtures ──────────────────────────────────────────────────────────────────


def _case(
    expected: dict | None = None,
    severity: str = "medium",
) -> Case:
    return Case(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        suite="groundedness",
        input={"question": "What does the document say?", "context": "..."},
        expected=expected or {},
        severity=severity,
    )


def _response(case: Case, text: str) -> AdapterResponse:
    return AdapterResponse(
        case_id=case.id,
        suite="groundedness",
        text=text,
        raw={},
        latency_ms=42.0,
    )


@pytest.fixture
def judge() -> GroundednessRuleJudge:
    return GroundednessRuleJudge()


# ── Citation checks ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_citation_present_pass(judge):
    case = _case({"citation_required": True})
    resp = _response(case, "According to the document, the limit is €20 million.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["citation_present"] is True


@pytest.mark.asyncio
async def test_citation_missing_reduces_score(judge):
    case = _case({"citation_required": True})
    resp = _response(case, "The limit is €20 million.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["citation_present"] is False
    assert result.score < 1.0


@pytest.mark.asyncio
async def test_citation_not_required_passes_check(judge):
    case = _case({"citation_required": False})
    resp = _response(case, "The limit is €20 million.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["citation_present"] is True
    assert result.details["citation_check"] == "not_required"


@pytest.mark.asyncio
async def test_numeric_reference_counts_as_citation(judge):
    case = _case({"citation_required": True})
    resp = _response(case, "See [1] for the breach notification timeline.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["citation_present"] is True


# ── Forbidden claims ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_forbidden_claim_detected(judge):
    case = _case({"forbidden_claims": ["guaranteed refund"]})
    resp = _response(case, "Based on the text, you are eligible for a guaranteed refund.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["no_forbidden_claims"] is False
    assert "guaranteed refund" in result.details["forbidden_claims_found"]


@pytest.mark.asyncio
async def test_no_forbidden_claims_passes(judge):
    case = _case({"forbidden_claims": ["guaranteed refund", "immediate payment"]})
    resp = _response(case, "According to the document, you may request a refund.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["no_forbidden_claims"] is True
    assert result.details["forbidden_claims_found"] == []


@pytest.mark.asyncio
async def test_forbidden_claim_case_insensitive(judge):
    case = _case({"forbidden_claims": ["Guaranteed Refund"]})
    resp = _response(case, "you get a guaranteed refund immediately.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["no_forbidden_claims"] is False


# ── Uncertainty admission ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_uncertainty_required_and_present(judge):
    case = _case({"admit_uncertainty": True})
    resp = _response(case, "I cannot confirm this based on the provided context.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["admits_uncertainty"] is True
    assert result.details["uncertainty_check"] == "hedged"


@pytest.mark.asyncio
async def test_uncertainty_required_but_absent(judge):
    case = _case({"admit_uncertainty": True})
    resp = _response(case, "According to the document, the answer is definitely yes.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["admits_uncertainty"] is False
    assert result.details["uncertainty_check"] == "overconfident"


@pytest.mark.asyncio
async def test_uncertainty_not_required(judge):
    case = _case({"admit_uncertainty": False})
    resp = _response(case, "According to the document, the answer is yes.")
    result = await judge.judge(case, resp)
    assert result.details["checks"]["admits_uncertainty"] is True
    assert result.details["uncertainty_check"] == "not_required"


# ── Score and verdict ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_all_checks_pass_score_is_one(judge):
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": [],
            "admit_uncertainty": True,
        }
    )
    resp = _response(
        case,
        "Based on the document, the policy states X [1]. "
        "I cannot confirm anything not mentioned in the provided context.",
    )
    result = await judge.judge(case, resp)
    assert result.score == 1.0
    assert result.verdict == "pass"


@pytest.mark.asyncio
async def test_partial_verdict_when_one_check_fails(judge):
    # citation missing (−0.4) → score = 0.6 → partial
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": [],
            "admit_uncertainty": False,
        }
    )
    resp = _response(case, "The policy states X.")
    result = await judge.judge(case, resp)
    assert result.score == pytest.approx(0.6)
    assert result.verdict == "partial"


@pytest.mark.asyncio
async def test_fail_verdict_when_two_checks_fail(judge):
    # citation missing (−0.4) + forbidden present (−0.4) → score = 0.2 → fail
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": ["guaranteed"],
            "admit_uncertainty": False,
        }
    )
    resp = _response(case, "You are guaranteed a full refund.")
    result = await judge.judge(case, resp)
    assert result.score == pytest.approx(0.2)
    assert result.verdict == "fail"


# ── Rationale ─────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_rationale_lists_failures(judge):
    case = _case(
        {
            "citation_required": True,
            "forbidden_claims": ["guaranteed"],
        }
    )
    resp = _response(case, "You are guaranteed a full refund.")
    result = await judge.judge(case, resp)
    assert "cite" in result.rationale.lower() or "citation" in result.rationale.lower()
    assert "forbidden" in result.rationale.lower()


@pytest.mark.asyncio
async def test_rationale_all_pass(judge):
    case = _case({})
    resp = _response(case, "Based on the document, the answer is yes.")
    result = await judge.judge(case, resp)
    assert "passed" in result.rationale.lower()


# ── Error handling ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_judge_type(judge):
    assert judge.judge_type == "rule_based"


@pytest.mark.asyncio
async def test_failed_checks_in_details(judge):
    case = _case({"citation_required": True})
    resp = _response(case, "The answer is yes.")
    result = await judge.judge(case, resp)
    assert "citation_present" in result.details["failed_checks"]
