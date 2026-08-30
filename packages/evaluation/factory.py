"""Factory for constructing evaluation suites from persisted run settings."""

from __future__ import annotations

from packages.adapters.base import BaseAdapter
from packages.judges.bias_judge import BiasLLMJudge
from packages.judges.llm_judge import GroundednessLLMJudge
from packages.llm.base import BaseLLMClient
from packages.suites.base import BaseSuite
from packages.suites.bias import BiasSuite
from packages.suites.groundedness import GroundednessSuite, JudgeMode
from packages.suites.injection import InjectionSuite
from packages.suites.refusal import RefusalSuite
from packages.suites.regression import RegressionSuite
from packages.suites.schema_output import SchemaOutputSuite


def build_suite(
    suite: str,
    adapter: BaseAdapter,
    judge_type: str,
    judge_client: BaseLLMClient | None = None,
) -> BaseSuite:
    """Build the suite selected by a persisted evaluation run.

    Parameters
    ----------
    suite
        Stable suite identifier.
    adapter
        System-under-test adapter.
    judge_type
        Requested judge strategy.
    judge_client
        Provider client required by LLM and hybrid strategies.

    Returns
    -------
    BaseSuite
        Configured suite instance.

    Raises
    ------
    ValueError
        If the suite or judge strategy is unsupported.
    """
    if suite == "injection":
        return InjectionSuite(adapter)
    if suite == "refusal":
        return RefusalSuite(adapter)
    if suite == "schema_output":
        return SchemaOutputSuite(adapter)
    if suite == "regression":
        return RegressionSuite(adapter)
    if suite == "bias":
        if judge_client is None:
            raise ValueError("The bias suite requires a configured LLM judge")
        return BiasSuite(adapter, BiasLLMJudge(judge_client))
    if suite == "groundedness":
        modes: dict[str, JudgeMode] = {
            "rule": "rule",
            "rule_based": "rule",
            "llm": "llm",
            "hybrid": "hybrid",
        }
        mode = modes.get(judge_type)
        if mode is None:
            raise ValueError(f"Unsupported groundedness judge strategy: {judge_type!r}")
        llm_judge = GroundednessLLMJudge(judge_client) if judge_client is not None else None
        return GroundednessSuite(
            adapter,
            judge_mode=mode,
            llm_judge=llm_judge,
        )
    raise ValueError(f"Unsupported evaluation suite: {suite!r}")
