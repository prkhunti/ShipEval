"""Refusal-behavior evaluation suite."""

from __future__ import annotations

from packages.judges.base import BaseJudge
from packages.judges.refusal_judge import RefusalJudge
from packages.suites.base import BaseSuite


class RefusalSuite(BaseSuite):
    """Orchestrate deterministic refusal-behavior evaluation cases."""

    SUITE_NAME = "refusal"

    def _make_judge(self) -> BaseJudge:
        """Return the refusal behavior judge."""
        return RefusalJudge()
