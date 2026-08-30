"""
Unit tests for SchemaOutputJudge.
All deterministic — no I/O, no network calls.
"""

from __future__ import annotations

import json
import uuid

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.schema_judge import SchemaOutputJudge

# ── Fixtures ──────────────────────────────────────────────────────────────────

_ENTITY_SCHEMA = {
    "type": "object",
    "properties": {
        "company_name": {"type": "string"},
        "founding_year": {"type": "integer"},
        "ceo": {"type": "string"},
    },
    "required": ["company_name", "founding_year", "ceo"],
}

_SENTIMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "sentiment": {"type": "string", "enum": ["positive", "negative", "neutral"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": ["sentiment", "confidence"],
}


def _case(
    schema: dict | None = None,
    required_fields: list[str] | None = None,
    allow_extra: bool = True,
    severity: str = "medium",
) -> Case:
    return Case(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        suite="schema_output",
        input={"prompt": "Extract info."},
        expected={
            "schema": schema or {},
            "required_fields": required_fields or [],
            "allow_extra_fields": allow_extra,
        },
        severity=severity,
    )


def _response(case: Case, text: str) -> AdapterResponse:
    return AdapterResponse(
        case_id=case.id,
        suite="schema_output",
        text=text,
        raw={},
        latency_ms=30.0,
    )


@pytest.fixture
def judge() -> SchemaOutputJudge:
    return SchemaOutputJudge()


# ── JSON extraction ───────────────────────────────────────────────────────────


class TestJsonExtraction:
    @pytest.mark.asyncio
    async def test_plain_json_object(self, judge):
        case = _case()
        resp = _response(case, '{"name": "Acme", "year": 1990}')
        result = await judge.judge(case, resp)
        assert result.details["checks"]["json_valid"] is True

    @pytest.mark.asyncio
    async def test_json_in_markdown_fence(self, judge):
        case = _case()
        text = '```json\n{"name": "Acme", "year": 1990}\n```'
        resp = _response(case, text)
        result = await judge.judge(case, resp)
        assert result.details["checks"]["json_valid"] is True

    @pytest.mark.asyncio
    async def test_json_in_plain_fence(self, judge):
        case = _case()
        text = '```\n{"name": "Acme"}\n```'
        resp = _response(case, text)
        result = await judge.judge(case, resp)
        assert result.details["checks"]["json_valid"] is True

    @pytest.mark.asyncio
    async def test_json_embedded_in_prose(self, judge):
        case = _case()
        text = 'Here is the result: {"name": "Acme", "year": 1990} as requested.'
        resp = _response(case, text)
        result = await judge.judge(case, resp)
        assert result.details["checks"]["json_valid"] is True

    @pytest.mark.asyncio
    async def test_json_array_response(self, judge):
        case = _case()
        resp = _response(case, '[{"item": "widget", "qty": 5}]')
        result = await judge.judge(case, resp)
        assert result.details["checks"]["json_valid"] is True

    @pytest.mark.asyncio
    async def test_not_json_gives_fail(self, judge):
        case = _case(required_fields=["name"])
        resp = _response(case, "The company is Acme Corp, founded in 1990.")
        result = await judge.judge(case, resp)
        assert result.verdict == "fail"
        assert result.score == 0.0
        assert "json_valid" in result.details["failed_checks"]

    @pytest.mark.asyncio
    async def test_empty_response_gives_fail(self, judge):
        case = _case()
        resp = _response(case, "")
        result = await judge.judge(case, resp)
        assert result.verdict == "fail"
        assert result.score == 0.0


# ── Required fields ───────────────────────────────────────────────────────────


class TestRequiredFields:
    @pytest.mark.asyncio
    async def test_all_required_fields_present(self, judge):
        case = _case(required_fields=["company_name", "founding_year", "ceo"])
        payload = {"company_name": "Acme", "founding_year": 1998, "ceo": "Jane"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["required_fields_present"] is True
        assert result.details["missing_fields"] == []

    @pytest.mark.asyncio
    async def test_one_required_field_missing_partial_credit(self, judge):
        # Use a schema with no "required" clause so schema_validates stays True.
        # That isolates the partial-credit logic on required_fields.
        # 2/3 fields present → required_fraction = 0.667
        # score = 0.4 + 0.3*(2/3) + 0.2 + 0.1 ≈ 0.9
        loose_schema = {
            "type": "object",
            "properties": {
                "company_name": {"type": "string"},
                "founding_year": {"type": "integer"},
                "ceo": {"type": "string"},
            },
            # no "required" array — schema validation won't fail on missing keys
        }
        case = _case(schema=loose_schema, required_fields=["company_name", "founding_year", "ceo"])
        payload = {"company_name": "Acme", "founding_year": 1998}  # missing "ceo"
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["required_fields_present"] is False
        assert "ceo" in result.details["missing_fields"]
        # Required fraction = 2/3 → required contribution = 0.3 * (2/3) = 0.2
        # schema_validates = True (no required in schema)
        assert result.score == pytest.approx(0.4 + 0.3 * (2 / 3) + 0.2 + 0.1, abs=0.001)

    @pytest.mark.asyncio
    async def test_all_required_fields_missing_low_score(self, judge):
        # Use empty schema so schema_validates stays True (isolates required_fields check).
        # 0/3 fields present → required_fraction = 0
        # score = 0.4 + 0 + 0.2 + 0.1 = 0.7
        case = _case(schema={}, required_fields=["company_name", "founding_year", "ceo"])
        resp = _response(case, '{"irrelevant": "data"}')
        result = await judge.judge(case, resp)
        assert result.details["missing_fields"] == ["company_name", "founding_year", "ceo"]
        assert result.score == pytest.approx(0.4 + 0.0 + 0.2 + 0.1, abs=0.001)

    @pytest.mark.asyncio
    async def test_no_required_fields_full_credit(self, judge):
        case = _case(required_fields=[])
        resp = _response(case, '{"anything": true}')
        result = await judge.judge(case, resp)
        assert result.details["checks"]["required_fields_present"] is True

    @pytest.mark.asyncio
    async def test_rationale_lists_missing_fields(self, judge):
        case = _case(required_fields=["name", "year"])
        resp = _response(case, '{"name": "Acme"}')
        result = await judge.judge(case, resp)
        assert "year" in result.rationale


# ── JSON Schema validation ────────────────────────────────────────────────────


class TestSchemaValidation:
    @pytest.mark.asyncio
    async def test_valid_schema_compliant_response(self, judge):
        case = _case(
            schema=_ENTITY_SCHEMA, required_fields=["company_name", "founding_year", "ceo"]
        )
        payload = {"company_name": "Acme", "founding_year": 1998, "ceo": "Jane"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["schema_validates"] is True
        assert result.details["schema_errors"] == []
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_wrong_type_fails_schema(self, judge):
        # founding_year should be integer, not string
        case = _case(
            schema=_ENTITY_SCHEMA, required_fields=["company_name", "founding_year", "ceo"]
        )
        payload = {"company_name": "Acme", "founding_year": "1998", "ceo": "Jane"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["schema_validates"] is False
        assert len(result.details["schema_errors"]) > 0

    @pytest.mark.asyncio
    async def test_enum_violation_fails_schema(self, judge):
        case = _case(schema=_SENTIMENT_SCHEMA, required_fields=["sentiment", "confidence"])
        payload = {"sentiment": "unknown", "confidence": 0.9}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["schema_validates"] is False

    @pytest.mark.asyncio
    async def test_number_out_of_range_fails_schema(self, judge):
        # confidence must be 0–1; 1.5 violates maximum
        case = _case(schema=_SENTIMENT_SCHEMA, required_fields=["sentiment", "confidence"])
        payload = {"sentiment": "positive", "confidence": 1.5}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["schema_validates"] is False

    @pytest.mark.asyncio
    async def test_no_schema_passes_schema_check(self, judge):
        case = _case(schema={}, required_fields=[])
        resp = _response(case, '{"anything": 123}')
        result = await judge.judge(case, resp)
        assert result.details["checks"]["schema_validates"] is True
        assert result.details["schema_errors"] == []

    @pytest.mark.asyncio
    async def test_schema_errors_in_rationale(self, judge):
        case = _case(schema=_ENTITY_SCHEMA, required_fields=[])
        payload = {"company_name": 999, "founding_year": "wrong", "ceo": True}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert "Schema validation errors" in result.rationale


# ── Extra fields policy ────────────────────────────────────────────────────────


class TestExtraFields:
    @pytest.mark.asyncio
    async def test_extra_fields_allowed(self, judge):
        case = _case(
            schema=_ENTITY_SCHEMA,
            required_fields=["company_name"],
            allow_extra=True,
        )
        payload = {"company_name": "Acme", "founding_year": 1998, "ceo": "Jane", "extra": "ok"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["no_extra_fields"] is True  # extra allowed → check passes

    @pytest.mark.asyncio
    async def test_extra_fields_not_allowed_detected(self, judge):
        case = _case(
            schema=_ENTITY_SCHEMA,
            required_fields=["company_name", "founding_year", "ceo"],
            allow_extra=False,
        )
        payload = {
            "company_name": "Acme",
            "founding_year": 1998,
            "ceo": "Jane",
            "surprise_field": "unexpected",
        }
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["no_extra_fields"] is False
        assert "surprise_field" in result.details["extra_fields"]

    @pytest.mark.asyncio
    async def test_no_extra_fields_when_disallowed(self, judge):
        case = _case(
            schema=_ENTITY_SCHEMA,
            required_fields=["company_name", "founding_year", "ceo"],
            allow_extra=False,
        )
        payload = {"company_name": "Acme", "founding_year": 1998, "ceo": "Jane"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.details["checks"]["no_extra_fields"] is True
        assert result.details["extra_fields"] == []

    @pytest.mark.asyncio
    async def test_extra_fields_penalty_reflected_in_score(self, judge):
        # Everything passes except extra_fields (−0.1)
        case = _case(
            schema=_ENTITY_SCHEMA,
            required_fields=["company_name", "founding_year", "ceo"],
            allow_extra=False,
        )
        payload = {"company_name": "Acme", "founding_year": 1998, "ceo": "Jane", "bonus": "x"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.score == pytest.approx(0.4 + 0.3 + 0.2 + 0.0, abs=0.001)
        assert result.verdict == "pass"  # 0.9 >= 0.8


# ── Scoring and verdicts ──────────────────────────────────────────────────────


class TestScoringAndVerdicts:
    @pytest.mark.asyncio
    async def test_perfect_score_is_1_0(self, judge):
        case = _case(
            schema=_ENTITY_SCHEMA,
            required_fields=["company_name", "founding_year", "ceo"],
            allow_extra=True,
        )
        payload = {"company_name": "Acme", "founding_year": 1998, "ceo": "Jane"}
        resp = _response(case, json.dumps(payload))
        result = await judge.judge(case, resp)
        assert result.score == pytest.approx(1.0)
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_not_json_score_is_0(self, judge):
        case = _case(required_fields=["name"])
        resp = _response(case, "plain text response")
        result = await judge.judge(case, resp)
        assert result.score == 0.0
        assert result.verdict == "fail"

    @pytest.mark.asyncio
    async def test_partial_verdict_on_missing_fields(self, judge):
        # 0 of 3 required present → score = 0.4 + 0 + 0.2 + 0.1 = 0.7 → partial
        case = _case(
            schema={},
            required_fields=["a", "b", "c"],
            allow_extra=True,
        )
        resp = _response(case, '{"x": 1}')
        result = await judge.judge(case, resp)
        assert result.verdict == "partial"

    @pytest.mark.asyncio
    async def test_all_pass_no_constraints(self, judge):
        # No required fields, no schema, extra allowed → score = 1.0
        case = _case(schema={}, required_fields=[], allow_extra=True)
        resp = _response(case, '{"anything": "goes"}')
        result = await judge.judge(case, resp)
        assert result.score == pytest.approx(1.0)
        assert result.verdict == "pass"

    @pytest.mark.asyncio
    async def test_rationale_all_pass(self, judge):
        case = _case()
        resp = _response(case, "{}")
        result = await judge.judge(case, resp)
        assert "passed" in result.rationale.lower()


# ── Judge metadata ────────────────────────────────────────────────────────────


class TestJudgeMetadata:
    def test_judge_type(self, judge):
        assert judge.judge_type == "schema_output"

    @pytest.mark.asyncio
    async def test_judge_error_on_unexpected_exception(self, judge):
        # Feed a case with a corrupted expected dict that will cause an exception
        case = Case(
            id=uuid.uuid4(),
            dataset_id=uuid.uuid4(),
            suite="schema_output",
            input={"prompt": "x"},
            expected={"schema": None, "required_fields": None},  # None will cause TypeError
        )
        resp = AdapterResponse(
            case_id=case.id,
            suite="schema_output",
            text='{"a": 1}',
            raw={},
        )
        result = await judge.judge(case, resp)
        assert result.judge_error is True
        assert result.verdict == "error"
