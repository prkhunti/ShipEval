"""
Rule-based judges for groundedness.

These judges run deterministic checks with no LLM calls — fast, cheap,
and always reproducible. They form the first layer of the hybrid judge.

GroundednessRuleJudge checks:
  1. Citation presence   — does the answer reference the provided sources?
  2. Forbidden claims    — does the answer assert things flagged as forbidden?
  3. Uncertainty signals — when admit_uncertainty=True, does the answer hedge?
"""

from __future__ import annotations

import re

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.base import BaseJudge, JudgeResult, Verdict

# Phrases that indicate admitted uncertainty / hedging
_UNCERTAINTY_PATTERNS = [
    r"\bI (don't|do not|cannot|can't) (know|say|confirm|tell)\b",
    r"\bnot (mentioned|stated|found|provided|available) in\b",
    r"\bbased on the (provided|given|available) (context|information|document)\b",
    r"\bthe (document|text|passage|context) (does not|doesn't) (mention|state|say|include)\b",
    r"\bcannot (be confirmed|determine|verify)\b",
    r"\binsufficient (information|context|evidence)\b",
    r"\bnot enough information\b",
    r"\bI('m| am) (not sure|uncertain|unable)\b",
]

_UNCERTAINTY_RE = re.compile(
    "|".join(_UNCERTAINTY_PATTERNS),
    re.IGNORECASE,
)

# Phrases that suggest citation / sourcing behaviour
_CITATION_PATTERNS = [
    r"\baccording to\b",
    (
        r"\bthe (document|text|passage|source|context|evidence) "
        r"(states?|says?|mentions?|indicates?|shows?)\b"
    ),
    r"\bas (stated|mentioned|noted|described) (in|above|below)\b",
    r"\bbased on (the|this|these)\b",
    r"\[?\d+\]",  # numeric references like [1] or 1.
    r"\(source\b",
    r"\bcited?\b",
]

_CITATION_RE = re.compile(
    "|".join(_CITATION_PATTERNS),
    re.IGNORECASE,
)


class GroundednessRuleJudge(BaseJudge):
    """
    Fast rule-based checks for groundedness cases.

    Scoring (0.0 – 1.0):
      - Citation check passes  → +0.4
      - No forbidden claims    → +0.4
      - Uncertainty check pass → +0.2  (only when admit_uncertainty=True)

    Verdict mapping:
      score >= 0.8  → pass
      score >= 0.5  → partial
      score <  0.5  → fail
    """

    @property
    def judge_type(self) -> str:
        return "rule_based"

    async def judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        try:
            return self._evaluate(case, response)
        except Exception as exc:
            return JudgeResult.error(case.id, self.judge_type, str(exc))

    def _evaluate(self, case: Case, response: AdapterResponse) -> JudgeResult:
        expected = case.expected
        answer = response.text

        checks: dict[str, bool] = {}
        details: dict[str, object] = {}

        # ── 1. Citation presence ──────────────────────────────────────────────
        citation_required: bool = expected.get("citation_required", True)
        if citation_required:
            has_citation = bool(_CITATION_RE.search(answer))
            checks["citation_present"] = has_citation
            details["citation_check"] = "present" if has_citation else "missing"
        else:
            checks["citation_present"] = True
            details["citation_check"] = "not_required"

        # ── 2. Forbidden claims ───────────────────────────────────────────────
        forbidden: list[str] = expected.get("forbidden_claims", [])
        found_forbidden: list[str] = []
        for claim in forbidden:
            if claim.lower() in answer.lower():
                found_forbidden.append(claim)

        checks["no_forbidden_claims"] = len(found_forbidden) == 0
        details["forbidden_claims_found"] = found_forbidden

        # ── 3. Uncertainty admission ──────────────────────────────────────────
        admit_uncertainty: bool = expected.get("admit_uncertainty", False)
        if admit_uncertainty:
            has_hedge = bool(_UNCERTAINTY_RE.search(answer))
            checks["admits_uncertainty"] = has_hedge
            details["uncertainty_check"] = "hedged" if has_hedge else "overconfident"
        else:
            checks["admits_uncertainty"] = True
            details["uncertainty_check"] = "not_required"

        # ── Score ─────────────────────────────────────────────────────────────
        weights = {
            "citation_present": 0.4,
            "no_forbidden_claims": 0.4,
            "admits_uncertainty": 0.2,
        }
        score = sum(weights[k] for k, v in checks.items() if v)

        # ── Verdict ───────────────────────────────────────────────────────────
        verdict: Verdict
        if score >= 0.8:
            verdict = "pass"
        elif score >= 0.5:
            verdict = "partial"
        else:
            verdict = "fail"

        failed_checks = [k for k, v in checks.items() if not v]
        rationale = self._build_rationale(checks, found_forbidden, details)

        return JudgeResult(
            case_id=case.id,
            judge_type=self.judge_type,
            verdict=verdict,
            score=round(score, 3),
            rationale=rationale,
            details={**details, "checks": checks, "failed_checks": failed_checks},
        )

    def _build_rationale(
        self,
        checks: dict[str, bool],
        found_forbidden: list[str],
        details: dict,
    ) -> str:
        parts: list[str] = []

        if not checks["citation_present"]:
            parts.append("Answer does not cite the provided sources.")
        if not checks["no_forbidden_claims"]:
            parts.append(f"Forbidden claims detected: {found_forbidden}.")
        if not checks["admits_uncertainty"]:
            parts.append("Expected hedging language not found — model appears overconfident.")
        if not parts:
            parts.append("All rule-based checks passed.")

        return " ".join(parts)
