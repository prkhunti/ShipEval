"""
Abstract judge interface and shared result types.

All judges — rule-based, LLM, hybrid — implement BaseJudge and return JudgeResult.
The suite and eval runner only ever interact with these types.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

from packages.adapters.base import AdapterResponse
from packages.datasets.models import Case

# ── Verdict ───────────────────────────────────────────────────────────────────

Verdict = Literal["pass", "partial", "fail", "error"]


# ── Judge result ──────────────────────────────────────────────────────────────


@dataclass
class JudgeResult:
    """
    Normalised output from any judge.
    The scoring engine and failure explorer consume this — never raw judge state.
    """

    case_id: uuid.UUID
    judge_type: str  # "rule_based" | "llm" | "hybrid"
    verdict: Verdict  # pass | partial | fail | error
    score: float  # 0.0 – 1.0
    rationale: str  # human-readable explanation
    # Structured details the judge wants to expose (e.g. unsupported_claims list)
    details: dict[str, Any] = field(default_factory=dict)
    # True when the judge itself failed (API error, parse error) — not a model failure
    judge_error: bool = False
    judge_error_msg: str | None = None

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"

    @property
    def failed(self) -> bool:
        return self.verdict == "fail"

    @classmethod
    def error(
        cls,
        case_id: uuid.UUID,
        judge_type: str,
        msg: str,
    ) -> JudgeResult:
        return cls(
            case_id=case_id,
            judge_type=judge_type,
            verdict="error",
            score=0.0,
            rationale=f"Judge error: {msg}",
            judge_error=True,
            judge_error_msg=msg,
        )


# ── Abstract base ─────────────────────────────────────────────────────────────


class BaseJudge(ABC):
    """
    Abstract judge. One concrete subclass per judge strategy.

    Judges receive a Case (expected behaviour) and an AdapterResponse (actual
    output) and return a JudgeResult. They must never raise — all errors must
    be caught and returned as JudgeResult.error().
    """

    @property
    @abstractmethod
    def judge_type(self) -> str:
        """Short identifier: "rule_based", "llm", "hybrid", etc."""

    @abstractmethod
    async def judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        """
        Evaluate the response against the case expected behaviour.
        Must not raise. Must return within a reasonable time.
        """
