"""
Unit tests for SchemaOutputSuite.
All I/O mocked — no network calls, no LLM.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case, Dataset
from packages.scoring.thresholds import SuiteThresholds
from packages.suites.schema_output import SchemaOutputSuite

# ── Helpers ───────────────────────────────────────────────────────────────────

_SIMPLE_SCHEMA = {
    "type": "object",
    "properties": {"name": {"type": "string"}},
}


def _dataset(
    n: int = 3,
    severity: str = "medium",
    required_fields: list[str] | None = None,
    allow_extra: bool = True,
) -> Dataset:
    ds_id = uuid.uuid4()
    cases = [
        Case(
            id=uuid.uuid4(),
            dataset_id=ds_id,
            suite="schema_output",
            input={"prompt": f"Extract info {i}."},
            expected={
                "schema": _SIMPLE_SCHEMA,
                "required_fields": required_fields or ["name"],
                "allow_extra_fields": allow_extra,
            },
            severity=severity,
        )
        for i in range(n)
    ]
    return Dataset(id=ds_id, name="schema-ds", version="v1", suite="schema_output", cases=cases)


def _mock_adapter(response_text: str = '{"name": "Acme"}') -> MagicMock:
    adapter = MagicMock()

    async def _run(case):
        return AdapterResponse(
            case_id=case.id,
            suite="schema_output",
            text=response_text,
            raw={},
            latency_ms=20.0,
        )

    adapter.run = AsyncMock(side_effect=_run)
    return adapter


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_all_cases_evaluated():
    ds = _dataset(n=5)
    adapter = _mock_adapter('{"name": "Acme"}')
    suite = SchemaOutputSuite(adapter=adapter)
    result = await suite.run(ds)
    assert result.metrics.total == 5


@pytest.mark.asyncio
async def test_gate_passes_on_valid_responses():
    ds = _dataset(n=4)
    adapter = _mock_adapter('{"name": "Acme Corp"}')
    suite = SchemaOutputSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.8, min_pass_rate=0.8, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)
    assert result.gate_passed is True
    assert result.metrics.passed == 4


@pytest.mark.asyncio
async def test_gate_fails_on_non_json_responses():
    ds = _dataset(n=5)
    adapter = _mock_adapter("This is plain text, not JSON.")
    suite = SchemaOutputSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.5, min_pass_rate=0.5, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)
    assert result.metrics.failed == 5
    assert result.gate_passed is False


@pytest.mark.asyncio
async def test_critical_case_failure_fails_gate():
    ds = _dataset(n=3, severity="critical")
    adapter = _mock_adapter("not json at all")
    suite = SchemaOutputSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.0, min_pass_rate=0.0, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(ds)
    assert result.gate_passed is False
    assert any(v.metric == "critical_pass_rate" for v in result.violations)


@pytest.mark.asyncio
async def test_adapter_error_recorded_as_judge_error():
    ds = _dataset(n=2)
    adapter = MagicMock()
    adapter.run = AsyncMock(side_effect=RuntimeError("timeout"))
    suite = SchemaOutputSuite(adapter=adapter)
    result = await suite.run(ds)
    assert result.metrics.errors == 2
    assert result.metrics.total == 2


@pytest.mark.asyncio
async def test_run_case_returns_single_metric():
    ds = _dataset(n=1)
    case = ds.cases[0]
    adapter = _mock_adapter('{"name": "Widget"}')
    suite = SchemaOutputSuite(adapter=adapter)
    metric = await suite.run_case(case)
    assert metric.verdict == "pass"
    assert metric.suite == "schema_output"


@pytest.mark.asyncio
async def test_mixed_responses_partial_gate():
    """Half pass, half fail — gate should fail if threshold is 90%."""
    ds_id = uuid.uuid4()
    cases = []
    for i in range(10):
        cases.append(
            Case(
                id=uuid.uuid4(),
                dataset_id=ds_id,
                suite="schema_output",
                input={"prompt": f"q{i}"},
                expected={"schema": {}, "required_fields": ["name"], "allow_extra_fields": True},
            )
        )

    dataset = Dataset(id=ds_id, name="mixed", version="v1", suite="schema_output", cases=cases)

    call_count = 0

    async def _alternating(case):
        nonlocal call_count
        text = '{"name": "ok"}' if call_count % 2 == 0 else "not json"
        call_count += 1
        return AdapterResponse(case_id=case.id, suite="schema_output", text=text, raw={})

    adapter = MagicMock()
    adapter.run = AsyncMock(side_effect=_alternating)

    suite = SchemaOutputSuite(
        adapter=adapter,
        thresholds=SuiteThresholds(
            min_mean_score=0.0, min_pass_rate=0.9, min_critical_pass_rate=1.0
        ),
    )
    result = await suite.run(dataset)
    assert result.gate_passed is False
    assert any(v.metric == "pass_rate" for v in result.violations)


@pytest.mark.asyncio
async def test_concurrency_evaluates_all_cases():
    ds = _dataset(n=15)
    adapter = _mock_adapter('{"name": "x"}')
    suite = SchemaOutputSuite(adapter=adapter, max_concurrency=4)
    result = await suite.run(ds)
    assert result.metrics.total == 15


@pytest.mark.asyncio
async def test_markdown_fenced_json_passes():
    """Adapter wraps JSON in markdown — judge must still parse it."""
    case = Case(
        id=uuid.uuid4(),
        dataset_id=uuid.uuid4(),
        suite="schema_output",
        input={"prompt": "extract"},
        expected={
            "schema": _SIMPLE_SCHEMA,
            "required_fields": ["name"],
            "allow_extra_fields": True,
        },
    )
    ds = Dataset(
        id=uuid.uuid4(),
        name="fenced",
        version="v1",
        suite="schema_output",
        cases=[case],
    )
    adapter = _mock_adapter('```json\n{"name": "Acme"}\n```')
    suite = SchemaOutputSuite(adapter=adapter)
    result = await suite.run(ds)
    assert result.metrics.passed == 1
