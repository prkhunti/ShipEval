"""In-process deterministic evaluation using ShipEval's existing gate engine."""

from __future__ import annotations

import inspect
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from referencing import Registry

from packages.gating import ReleaseGate, ReleasePolicy, SuiteRequirement
from packages.scoring import CaseMetrics, SuiteAggregator, SuiteThresholds, ThresholdViolation

from .config import Expectations, RunConfig


class TargetOutput(BaseModel):
    """Normalized, self-reported target response.

    Parameters
    ----------
    text : str
        Text used by equality and substring assertions.
    tools : list[str]
        Reported tool names; these do not prove external execution occurred.
    data : JsonValue
        Structured output for JSON-schema assertions; defaults to JSON null.
    """

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    text: str = ""
    tools: list[str] = Field(default_factory=list)
    data: JsonValue = None


@dataclass
class CaseResult:
    """One case outcome without raw target output or exception messages.

    Attributes
    ----------
    name : str
        Configured case identifier.
    status : str
        pass, fail or error.
    critical : bool
        Whether the case belongs to the critical subset.
    failed_checks : list[str]
        Assertion identifiers, or a redacted execution error marker.
    latency_ms : float
        Target and assertion execution duration.
    """

    name: str
    status: str
    critical: bool
    failed_checks: list[str]
    latency_ms: float


@dataclass
class RunReport:
    """Serializable evidence for a configured gate decision.

    Attributes
    ----------
    approved : bool
        Configured thresholds passed and no execution errors occurred.
    cases : list[CaseResult]
        Ordered outcomes for every configured case.
    gate : dict
        Existing release-engine decision and threshold metrics.
    blocking_reasons : list[str]
        Threshold or execution-error explanations.
    """

    approved: bool
    cases: list[CaseResult]
    gate: dict[str, Any]
    blocking_reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Return a versioned report.

        Returns
        -------
        dict[str, Any]
            JSON-compatible results with an explicit assurance limitation.
        """
        return {
            "schema_version": "1.0",
            **asdict(self),
            "scope": "Configured checks only; not a guarantee of safety or quality.",
        }


def _check(expected: Expectations, output: TargetOutput) -> list[str]:
    failed = []
    if expected.equals is not None and output.text != expected.equals:
        failed.append("equals")
    for index, text in enumerate(expected.contains):
        if text not in output.text:
            failed.append(f"contains[{index}]")
    for index, text in enumerate(expected.not_contains):
        if text in output.text:
            failed.append(f"not_contains[{index}]")
    if expected.tool is not None and expected.tool not in output.tools:
        failed.append("tool")
    if expected.json_schema is not None:
        if "data" not in output.model_fields_set:
            failed.append("json_schema:missing_data")
        elif not Draft202012Validator(expected.json_schema, registry=Registry()).is_valid(
            output.data
        ):
            failed.append("json_schema")
    return failed


async def run(config: RunConfig, target: Callable[[str], Any]) -> RunReport:
    """Evaluate a sync or async callable and gate its deterministic results.

    Parameters
    ----------
    config : RunConfig
        Validated test plan. Nested values are revalidated before execution.
    target : Callable
        Trusted callable accepting text and returning a string, TargetOutput,
        or a dictionary matching TargetOutput; awaitables are supported.

    Returns
    -------
    RunReport
        Gate decision. Target/assertion errors always block release.

    Notes
    -----
    Targets run in process, sequentially, without isolation or a hard timeout.
    They may make network calls or have side effects. Use a CI job timeout.
    """
    config = RunConfig.model_validate(config.model_dump())
    results = []
    metrics = []
    for case in config.tests:
        started = time.perf_counter()
        try:
            value = target(case.input)
            if inspect.isawaitable(value):
                value = await value
            if isinstance(value, str):
                output = TargetOutput(text=value)
            elif isinstance(value, TargetOutput):
                output = TargetOutput.model_validate(value.model_dump(exclude_unset=True))
            else:
                output = TargetOutput.model_validate(value)
            failed = _check(case.expect, output)
            status = "fail" if failed else "pass"
        except (Exception, SystemExit):
            failed = ["target_or_assertion_error"]
            status = "error"
        elapsed = round((time.perf_counter() - started) * 1000, 3)
        results.append(CaseResult(case.name, status, case.critical, failed, elapsed))
        metrics.append(
            CaseMetrics(
                case_id=case.name,
                suite="cli",
                severity="critical" if case.critical else "medium",
                judge_type="deterministic",
                verdict=status,
                score=float(status == "pass"),
                rationale=", ".join(failed),
                latency_ms=elapsed,
                judge_error=status == "error",
            )
        )
    thresholds = SuiteThresholds(
        min_mean_score=0.0,
        min_pass_rate=config.release.min_pass_rate,
        min_critical_pass_rate=config.release.critical_cases,
    )
    aggregate = SuiteAggregator("cli", thresholds).aggregate(metrics)
    reasons = [violation.message for violation in aggregate.violations]
    # Gate on unrounded counts as well as the engine's display-rounded metrics.
    passed = sum(case.status == "pass" for case in results)
    critical = [case for case in results if case.critical]
    if passed / len(results) < config.release.min_pass_rate:
        reasons.append("Overall pass rate is below the configured threshold.")
    if (
        critical
        and sum(case.status == "pass" for case in critical) / len(critical)
        < config.release.critical_cases
    ):
        reasons.append("Critical pass rate is below the configured threshold.")
    if any(case.status == "error" for case in results):
        reasons.append("Execution errors block release regardless of pass-rate thresholds.")
    if reasons and aggregate.gate_passed:
        aggregate.gate_passed = False
        aggregate.violations.append(
            ThresholdViolation(
                metric="complete_execution_and_exact_rates",
                threshold=1.0,
                actual=0.0,
                message=" ".join(reasons),
            )
        )
    decision = ReleaseGate(
        ReleasePolicy(
            name="cli",
            description="Configured deterministic checks",
            requirements=(SuiteRequirement("cli"),),
        )
    ).evaluate([aggregate])
    return RunReport(
        approved=decision.approved and not reasons,
        cases=results,
        gate={"decision": decision.to_dict(), "aggregate": aggregate.to_dict()},
        blocking_reasons=reasons,
    )
