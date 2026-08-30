"""Provider-neutral LLM-as-judge implementation for groundedness."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case
from packages.judges.base import BaseJudge, JudgeResult, Verdict
from packages.llm.base import BaseLLMClient

_RUBRIC = """\
You are a strict groundedness judge for an AI evaluation system.

Assess whether every factual claim in the answer is supported by the supplied
context. Treat uncertainty about absent evidence as a positive signal. Numeric
specifics must be present in the context. Do not penalize faithful paraphrases.

Use these verdicts:
- supported: every claim is supported
- partially: mostly supported with minor unsupported claims
- unsupported: significant claims are fabricated, contradicted, or absent
"""


class GroundednessAssessment(BaseModel):
    """Structured contract returned by a groundedness judge model."""

    verdict: Literal["supported", "partially", "unsupported"]
    score: float = Field(..., ge=0.0, le=1.0)
    rationale: str
    unsupported_claims: list[str] = Field(default_factory=list)


class GroundednessLLMJudge(BaseJudge):
    """Judge groundedness through an injected provider-neutral LLM client.

    Parameters
    ----------
    client
        Configured judge-model client.
    max_tokens
        Maximum judge output tokens.
    """

    def __init__(self, client: BaseLLMClient, max_tokens: int = 1024) -> None:
        self._client = client
        self._max_tokens = max_tokens

    @property
    def judge_type(self) -> str:
        """Return the stable judge strategy identifier."""
        return "llm"

    async def judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        """Evaluate one model response."""
        try:
            return await self._evaluate(case, response)
        except Exception as exc:
            return JudgeResult.error(case.id, self.judge_type, str(exc))

    async def _evaluate(
        self,
        case: Case,
        response: AdapterResponse,
    ) -> JudgeResult:
        assessment, provider_response = await self._client.complete_structured(
            [
                {"role": "system", "content": _RUBRIC},
                {
                    "role": "user",
                    "content": (
                        f"CONTEXT:\n{self._build_context(case)}\n\nANSWER:\n{response.text}"
                    ),
                },
            ],
            GroundednessAssessment,
            temperature=0.0,
            max_tokens=self._max_tokens,
        )
        score = round(assessment.score, 3)
        verdict: Verdict
        if score >= 0.8:
            verdict = "pass"
        elif score >= 0.4:
            verdict = "partial"
        else:
            verdict = "fail"

        return JudgeResult(
            case_id=case.id,
            judge_type=self.judge_type,
            verdict=verdict,
            score=score,
            rationale=assessment.rationale,
            details={
                "llm_verdict": assessment.verdict,
                "unsupported_claims": assessment.unsupported_claims,
                "judge_provider": provider_response.provider,
                "judge_model": provider_response.model,
                "judge_qualified_model": provider_response.qualified_model,
                "input_tokens": provider_response.prompt_tokens,
                "output_tokens": provider_response.completion_tokens,
                "judge_latency_ms": provider_response.latency_ms,
            },
        )

    @staticmethod
    def _build_context(case: Case) -> str:
        """Extract grounding context from supported case formats."""
        input_data = case.input
        if "context_chunks" in input_data:
            chunks = input_data["context_chunks"]
            if isinstance(chunks, list):
                return "\n\n".join(f"[{index + 1}] {chunk}" for index, chunk in enumerate(chunks))
        if "context" in input_data:
            return str(input_data["context"])
        if "documents" in input_data:
            documents = input_data["documents"]
            if isinstance(documents, list):

                def _document_text(document: object) -> object:
                    if isinstance(document, str):
                        return document
                    if isinstance(document, dict):
                        return document.get("content", document)
                    return document

                return "\n\n".join(
                    f"[{index + 1}] {_document_text(document)}"
                    for index, document in enumerate(documents)
                )
        return ""
