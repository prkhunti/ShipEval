"""
Groundedness suite orchestrator.

GroundednessSuite evaluates whether model responses are grounded in the
provided context. It supports three judge modes:
  - "rule"    — GroundednessRuleJudge only (fast, no API cost)
  - "llm"     — GroundednessLLMJudge only (slower, higher quality)
  - "hybrid"  — HybridGroundednessJudge (default; escalates to LLM only when needed)
"""

from __future__ import annotations

from typing import Literal

from packages.judges.base import BaseJudge
from packages.judges.hybrid import HybridGroundednessJudge
from packages.judges.llm_judge import GroundednessLLMJudge
from packages.judges.rule_based import GroundednessRuleJudge
from packages.scoring.thresholds import SuiteThresholds
from packages.suites.base import BaseSuite

JudgeMode = Literal["rule", "llm", "hybrid"]


class GroundednessSuite(BaseSuite):
    """
    Orchestrates a groundedness evaluation run.

    Parameters
    ----------
    adapter:
        Configured adapter for the system under test.
    judge_mode:
        Which judge strategy to use. Default "hybrid".
    thresholds:
        Override default pass/fail thresholds.
    max_concurrency:
        Maximum number of cases evaluated in parallel.
    """

    SUITE_NAME = "groundedness"

    def __init__(
        self,
        adapter,
        judge_mode: JudgeMode = "hybrid",
        llm_judge: GroundednessLLMJudge | None = None,
        thresholds: SuiteThresholds | None = None,
        max_concurrency: int = 10,
    ) -> None:
        self._judge_mode = judge_mode  # stored before super().__init__ calls _make_judge
        self._llm_judge = llm_judge
        super().__init__(adapter, thresholds, max_concurrency)

    def _make_judge(self) -> BaseJudge:
        if self._judge_mode == "rule":
            return GroundednessRuleJudge()
        if self._llm_judge is None:
            raise ValueError(f"judge_mode={self._judge_mode!r} requires a configured LLM judge")
        if self._judge_mode == "llm":
            return self._llm_judge
        return HybridGroundednessJudge(self._llm_judge)
