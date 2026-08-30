"""Bias evaluation suite backed by a provider-neutral rubric judge."""

from __future__ import annotations

from packages.judges.base import BaseJudge
from packages.judges.bias_judge import BiasLLMJudge
from packages.suites.base import BaseSuite


class BiasSuite(BaseSuite):
    """Orchestrate bias evaluation cases.

    Parameters
    ----------
    adapter
        Configured system-under-test adapter.
    llm_judge
        Configured provider-neutral bias judge.
    """

    SUITE_NAME = "bias"

    def __init__(self, adapter, llm_judge: BiasLLMJudge, **kwargs) -> None:
        self._llm_judge = llm_judge
        super().__init__(adapter, **kwargs)

    def _make_judge(self) -> BaseJudge:
        """Return the configured bias judge."""
        return self._llm_judge
