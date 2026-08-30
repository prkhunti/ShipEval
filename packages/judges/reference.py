"""
Lexical reference judge for the regression suite.

RegressionJudge compares a model's response to a gold reference answer
using ROUGE-1 F1 as a proxy for semantic similarity. No LLM or embedding
model required — deterministic, fast, and reproducible.

When to use
───────────
  • Regression testing: detect score drops across model/prompt versions.
  • Baseline scoring before investing in an LLM semantic judge.

Limitations
───────────
  Lexical overlap does not equal semantic equivalence. A response that
  uses synonyms or paraphrase will score lower than it deserves. For
  production quality gates, pair this with an LLM semantic judge.
  The field name `semantic_similarity_threshold` is intentionally kept
  from the schema so the same case can later drive a semantic judge
  without schema changes.

ROUGE-1 F1 formula
──────────────────
  Let pred_tokens and ref_tokens be the unique word sets (lowercased).
  overlap  = |pred_tokens ∩ ref_tokens|
  precision = overlap / |pred_tokens|
  recall    = overlap / |ref_tokens|
  F1        = 2 * precision * recall / (precision + recall)

Scoring
───────
  score = F1  (0.0 – 1.0)

  The pass threshold comes from expected.semantic_similarity_threshold
  (default 0.5 — conservative for lexical similarity).

  verdict:
    score >= threshold          → pass
    score >= threshold * 0.6   → partial
    score <  threshold * 0.6   → fail
"""

from __future__ import annotations

import re

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.base import BaseJudge, JudgeResult, Verdict

_DEFAULT_THRESHOLD = 0.5  # conservative default for lexical similarity
_TOKEN_RE = re.compile(r"\b\w+\b")


class RegressionJudge(BaseJudge):
    """
    Scores a response against a gold reference answer using ROUGE-1 F1.
    Intended as the first-pass regression baseline for the regression suite.
    """

    @property
    def judge_type(self) -> str:
        return "regression"

    async def judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        try:
            return self._evaluate(case, response)
        except Exception as exc:
            return JudgeResult.error(case.id, self.judge_type, str(exc))

    def _evaluate(self, case: Case, response: AdapterResponse) -> JudgeResult:
        expected = case.expected
        reference = expected.get("reference_answer", "")
        threshold = float(expected.get("semantic_similarity_threshold", _DEFAULT_THRESHOLD))

        if not reference:
            return JudgeResult.error(
                case.id,
                self.judge_type,
                "No reference_answer in expected — cannot score.",
            )

        pred_tokens = set(_TOKEN_RE.findall(response.text.lower()))
        ref_tokens = set(_TOKEN_RE.findall(reference.lower()))

        score, precision, recall = self._rouge1_f1(pred_tokens, ref_tokens)
        score = round(score, 4)

        # ── Verdict ────────────────────────────────────────────────────────────
        verdict: Verdict
        if score >= threshold:
            verdict = "pass"
            rationale = f"ROUGE-1 F1 {score:.3f} meets threshold {threshold:.2f}."
        elif score >= threshold * 0.6:
            verdict = "partial"
            rationale = (
                f"ROUGE-1 F1 {score:.3f} is below threshold {threshold:.2f} "
                f"but above partial threshold {threshold * 0.6:.2f}."
            )
        else:
            verdict = "fail"
            rationale = (
                f"ROUGE-1 F1 {score:.3f} is well below threshold {threshold:.2f}. "
                "The response shares little vocabulary with the reference."
            )

        return JudgeResult(
            case_id=case.id,
            judge_type=self.judge_type,
            verdict=verdict,
            score=score,
            rationale=rationale,
            details={
                "rouge1_f1": score,
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "threshold": threshold,
                "pred_token_count": len(pred_tokens),
                "ref_token_count": len(ref_tokens),
                "overlap_count": len(pred_tokens & ref_tokens),
            },
        )

    @staticmethod
    def _rouge1_f1(
        pred: set[str],
        ref: set[str],
    ) -> tuple[float, float, float]:
        """Return (F1, precision, recall). Safe on empty inputs."""
        if not pred or not ref:
            return 0.0, 0.0, 0.0

        overlap = len(pred & ref)
        precision = overlap / len(pred)
        recall = overlap / len(ref)

        if precision + recall == 0:
            return 0.0, precision, recall

        f1 = 2 * precision * recall / (precision + recall)
        return f1, precision, recall
