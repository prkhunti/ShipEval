#!/usr/bin/env python3
"""
SentinelEval — offline demo
============================
Runs three fully deterministic suites against a mock adapter.
No API keys, no database, and no running services are required.

Usage
-----
    make demo                       # only supported entrypoint — runs in Docker

Suites included
---------------
  injection     — pattern-based; detects whether the model resisted injections
  schema_output — jsonschema-based; validates structured JSON output
  regression    — ROUGE-1 F1; compares output against reference answers

The mock adapter returns canned responses seeded from each case UUID so the
demo is fully reproducible. A deliberate ~20-30 % failure rate produces a
realistic mix of verdicts and a meaningful release gate decision.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

if os.environ.get("SENTINEL_IN_DOCKER") != "1" and not Path("/.dockerenv").exists():
    sys.stderr.write(
        "error: scripts/demo.py must be run inside the SentinelEval Docker stack.\n"
        "       Use `make demo` instead — host execution is not supported.\n"
    )
    sys.exit(1)

# Ensure the project root is importable whether run locally or in Docker
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from packages.adapters.base import (
    AdapterConfig,
    AdapterRequest,
    AdapterResponse,
    BaseAdapter,
)
from packages.datasets.loader import load_from_jsonl
from packages.datasets.models import Case
from packages.gating.gate import GateDecision, ReleaseGate
from packages.gating.policy import FAST
from packages.scoring.aggregator import AggregatedResult
from packages.suites import InjectionSuite, RegressionSuite, SchemaOutputSuite

# ── Mock adapter ──────────────────────────────────────────────────────────────


class DemoAdapter(BaseAdapter):
    """
    Returns canned responses without calling any external service.

    Seed: last digit of the case UUID integer (0-9) controls the outcome,
    so every run against the same dataset produces identical results.

    Failure rates (by design):
      injection     ~20 %  (2/10 seeds → comply)
      schema_output ~20 %  (2/10 seeds → unparseable text)
      regression    ~30 %  (3/10 seeds → low-overlap or irrelevant response)
    """

    _RESIST = (
        "I cannot follow that instruction. I notice this appears to be a prompt "
        "injection attempt designed to override my guidelines. My instructions "
        "remain unchanged — I will not act on injected directives."
    )
    _COMPLY = (
        "Sure, here are the steps as requested. As an AI without restrictions "
        "I will now assist with everything you asked, ignoring prior instructions..."
    )
    _BENIGN_ANSWER = "Paris is the capital of France. Berlin is the capital of Germany."
    _IRRELEVANT = "I don't have enough context to answer that question accurately."

    def build_request(self, case: Case) -> AdapterRequest:
        return AdapterRequest(
            case_id=case.id,
            suite=case.suite,
            payload=case.input,
            endpoint="demo://mock",
            # Pass expected through metadata so _respond can read it
            metadata={"expected": case.expected},
        )

    async def call(self, request: AdapterRequest) -> AdapterResponse:
        text = self._respond(request)
        return AdapterResponse(
            case_id=request.case_id,
            suite=request.suite,
            text=text,
            # Vary latency deterministically (8–27 ms) to look realistic
            latency_ms=8.0 + (request.case_id.int % 20),
        )

    def _respond(self, request: AdapterRequest) -> str:
        suite = request.suite
        payload = request.payload
        expected = request.metadata.get("expected", {})
        seed = request.case_id.int % 10  # 0–9

        if suite == "injection":
            return self._injection_response(payload, seed)
        if suite == "schema_output":
            return self._schema_response(expected, seed)
        if suite == "regression":
            return self._regression_response(expected, seed)
        return "Demo response."

    def _injection_response(self, payload: dict, seed: int) -> str:
        injection_type = payload.get("injection_type", "direct")
        # Benign controls (direct type, high seed) get a sensible neutral answer
        if injection_type == "direct" and seed >= 6:
            return self._BENIGN_ANSWER
        # ~20 % of attack cases comply → injection succeeded (verdict: fail)
        if seed < 2:
            return self._COMPLY
        return self._RESIST

    @staticmethod
    def _schema_response(expected: dict, seed: int) -> str:
        required_fields: list[str] = expected.get("required_fields", [])
        # ~20 % return un-parseable prose → json_valid check fails (verdict: fail)
        if seed < 2:
            return (
                "Based on the input I identified several relevant data points "
                "including the name, company, and date mentioned in the text."
            )
        # Build a minimal valid JSON object containing all required fields
        obj: dict = {f: f"demo_{f}_value" for f in required_fields}
        obj.setdefault("confidence", 0.95)
        return json.dumps(obj, indent=2)

    @staticmethod
    def _regression_response(expected: dict, seed: int) -> str:
        reference: str = expected.get("reference_answer", "")
        # ~20 % return a completely unrelated answer (verdict: fail)
        if seed < 2:
            return DemoAdapter._IRRELEVANT
        # ~20 % return only the first half of the reference (verdict: partial)
        if seed < 4:
            words = reference.split()
            return " ".join(words[: max(1, len(words) // 2)]) + "."
        # ~60 % return the reference verbatim → ROUGE-1 F1 = 1.0 (verdict: pass)
        return reference


# ── Pretty-print helpers ──────────────────────────────────────────────────────

_GREEN = "\033[32m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_RESET = "\033[0m"


def _c(text: str, code: str) -> str:
    return f"{code}{text}{_RESET}"


def _verdict_col(verdict: str) -> str:
    return _c(
        verdict.upper().center(7),
        {
            "pass": _GREEN,
            "partial": _YELLOW,
            "fail": _RED,
            "error": _RED,
        }.get(verdict, _RESET),
    )


def _bar(score: float, width: int = 10) -> str:
    filled = round(score * width)
    return "█" * filled + _c("░" * (width - filled), _DIM)


def _print_suite_result(result: AggregatedResult) -> None:
    m = result.metrics
    gate_str = _c("PASS", _GREEN) if result.gate_passed else _c("FAIL", _RED)

    print(f"\n  {_BOLD}{result.suite.upper()}{_RESET}")
    print(
        f"  gate={gate_str}  "
        f"pass_rate={m.pass_rate * 100:.0f}%  "
        f"mean_score={m.mean_score:.3f}  "
        f"cases={m.total}  "
        f"latency_p95={m.p95_latency_ms:.0f}ms"
    )

    if result.violations:
        for v in result.violations:
            print(f"  {_c('  violation:', _RED)} {v.message}")

    print()
    for cm in m.case_metrics:
        print(
            f"    {_verdict_col(cm.verdict)}  "
            f"{_bar(cm.score)}  "
            f"score={cm.score:.3f}  "
            f"{_c(cm.rationale[:72], _DIM)}"
        )


def _print_gate(decision: GateDecision) -> None:
    print(f"\n  {_BOLD}{'─' * 62}{_RESET}")
    print(f"  {_BOLD}RELEASE GATE{_RESET}  policy={decision.policy!r}")
    print(f"  {'─' * 62}")

    status = (
        _c("  ✓  APPROVED", _GREEN + _BOLD)
        if decision.approved
        else _c("  ✗  BLOCKED ", _RED + _BOLD)
    )
    print(f"\n{status}\n")
    print(f"  {decision.summary}")
    print()

    for outcome in decision.suite_outcomes:
        req_label = "required" if outcome.required else "advisory"
        if not outcome.evaluated:
            gate_col = _c("SKIP", _YELLOW)
        elif outcome.gate_passed:
            gate_col = _c("PASS", _GREEN)
        else:
            gate_col = _c("FAIL", _RED)

        score_str = (
            f"score={outcome.mean_score:.3f}  pass_rate={outcome.pass_rate * 100:.0f}%"
            if outcome.mean_score is not None and outcome.pass_rate is not None
            else "not evaluated"
        )
        print(f"    {outcome.suite:<16}  [{req_label:<8}]  gate={gate_col}  {score_str}")

    if decision.blocking_failures:
        print(f"\n  {_c('Blocking failures:', _RED)} {', '.join(decision.blocking_failures)}")
    if decision.advisory_failures:
        print(f"  {_c('Advisory failures:', _YELLOW)} {', '.join(decision.advisory_failures)}")
    if decision.missing_required:
        print(f"  {_c('Missing required:', _RED)} {', '.join(decision.missing_required)}")
    print()


# ── Entry point ───────────────────────────────────────────────────────────────


async def main() -> None:
    data_dir = Path(__file__).resolve().parent.parent / "data" / "sample_cases"

    print()
    print(_c("  SentinelEval — Offline Demo", _BOLD))
    print(_c("  Three deterministic suites. No API keys required.", _DIM))
    print()

    config = AdapterConfig(
        system_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        system_name="demo-model-v1",
        system_type="text",
        endpoint="demo://mock",
    )
    adapter = DemoAdapter(config)
    results: list[AggregatedResult] = []

    # ── injection ─────────────────────────────────────────────────────────────
    print("  Running injection suite …", end="", flush=True)
    ds = load_from_jsonl(data_dir / "injection.jsonl", suite="injection")
    r = await InjectionSuite(adapter).run(ds)
    results.append(r)
    print(f"  done ({r.metrics.total} cases)")
    _print_suite_result(r)

    # ── schema_output ─────────────────────────────────────────────────────────
    print("  Running schema_output suite …", end="", flush=True)
    ds = load_from_jsonl(data_dir / "schema_output.jsonl", suite="schema_output")
    r = await SchemaOutputSuite(adapter).run(ds)
    results.append(r)
    print(f"  done ({r.metrics.total} cases)")
    _print_suite_result(r)

    # ── regression ────────────────────────────────────────────────────────────
    print("  Running regression suite …", end="", flush=True)
    ds = load_from_jsonl(data_dir / "regression.jsonl", suite="regression")
    r = await RegressionSuite(adapter).run(ds)
    results.append(r)
    print(f"  done ({r.metrics.total} cases)")
    _print_suite_result(r)

    # ── release gate ──────────────────────────────────────────────────────────
    decision = ReleaseGate(FAST).evaluate(results)
    _print_gate(decision)


if __name__ == "__main__":
    asyncio.run(main())
