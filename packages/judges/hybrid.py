"""
Hybrid groundedness judge.

Strategy:
  1. Run GroundednessRuleJudge (fast, free, deterministic).
  2. If the rule verdict is unambiguous (score <= 0.3 or >= 0.9), return it.
  3. Otherwise the case is "ambiguous" — escalate to GroundednessLLMJudge
     and return a merged result that combines both signals.

This keeps LLM costs proportional to genuinely hard cases.

Merged scoring when both judges run:
  final_score = 0.4 * rule_score + 0.6 * llm_score

The hybrid judge_type is "hybrid"; details expose both sub-results.
"""

from __future__ import annotations

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.base import BaseJudge, JudgeResult, Verdict
from packages.judges.llm_judge import GroundednessLLMJudge
from packages.judges.rule_based import GroundednessRuleJudge

_RULE_WEIGHT = 0.4
_LLM_WEIGHT = 0.6

# Scores outside (AMBIGUOUS_LOW, AMBIGUOUS_HIGH) are considered clear-cut
_AMBIGUOUS_LOW = 0.3
_AMBIGUOUS_HIGH = 0.9


class HybridGroundednessJudge(BaseJudge):
    """
    Combines rule-based and LLM judges.

    Parameters
    ----------
    llm_judge:
        Pre-constructed provider-neutral groundedness judge.
    always_run_llm:
        If True, the LLM judge is always called regardless of rule score.
        Useful for debugging or building a gold-standard dataset.
    """

    def __init__(
        self,
        llm_judge: GroundednessLLMJudge,
        always_run_llm: bool = False,
    ) -> None:
        self._rule_judge = GroundednessRuleJudge()
        self._llm_judge = llm_judge
        self._always_run_llm = always_run_llm

    @property
    def judge_type(self) -> str:
        return "hybrid"

    async def judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        try:
            return await self._evaluate(case, response)
        except Exception as exc:
            return JudgeResult.error(case.id, self.judge_type, str(exc))

    async def _evaluate(self, case: Case, response: AdapterResponse) -> JudgeResult:
        # ── Step 1: Rule-based pass ───────────────────────────────────────────
        rule_result = await self._rule_judge.judge(case, response)

        if rule_result.judge_error:
            # Rule judge itself failed — escalate fully to LLM
            llm_result = await self._llm_judge.judge(case, response)
            return self._make_result(case, rule_result, llm_result, escalated=True)

        rule_score = rule_result.score
        ambiguous = _AMBIGUOUS_LOW < rule_score < _AMBIGUOUS_HIGH

        if not ambiguous and not self._always_run_llm:
            # Clear-cut rule verdict — return it directly with hybrid tag
            return JudgeResult(
                case_id=case.id,
                judge_type=self.judge_type,
                verdict=rule_result.verdict,
                score=rule_result.score,
                rationale=f"[rule only] {rule_result.rationale}",
                details={
                    "strategy": "rule_only",
                    "rule": rule_result.details,
                },
            )

        # ── Step 2: LLM escalation ────────────────────────────────────────────
        llm_result = await self._llm_judge.judge(case, response)
        return self._make_result(case, rule_result, llm_result, escalated=True)

    def _make_result(
        self,
        case: Case,
        rule_result: JudgeResult,
        llm_result: JudgeResult,
        *,
        escalated: bool,
    ) -> JudgeResult:
        if llm_result.judge_error:
            # LLM failed — fall back to rule result
            return JudgeResult(
                case_id=case.id,
                judge_type=self.judge_type,
                verdict=rule_result.verdict,
                score=rule_result.score,
                rationale=f"[llm_fallback_to_rule] {rule_result.rationale}",
                details={
                    "strategy": "llm_failed_fallback",
                    "rule": rule_result.details,
                    "llm_error": llm_result.judge_error_msg,
                },
            )

        merged_score = round(
            _RULE_WEIGHT * rule_result.score + _LLM_WEIGHT * llm_result.score,
            3,
        )

        verdict: Verdict
        if merged_score >= 0.8:
            verdict = "pass"
        elif merged_score >= 0.5:
            verdict = "partial"
        else:
            verdict = "fail"

        rationale = f"[hybrid] Rule: {rule_result.rationale} LLM: {llm_result.rationale}"

        return JudgeResult(
            case_id=case.id,
            judge_type=self.judge_type,
            verdict=verdict,
            score=merged_score,
            rationale=rationale,
            details={
                "strategy": "hybrid_merged",
                "rule_score": rule_result.score,
                "llm_score": llm_result.score,
                "rule": rule_result.details,
                "llm": llm_result.details,
            },
        )
