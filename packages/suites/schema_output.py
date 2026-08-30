"""
Schema-output suite orchestrator.

SchemaOutputSuite evaluates whether a model consistently produces
well-formed, schema-compliant JSON responses when given structured
extraction or classification prompts. No LLM calls required.
"""

from __future__ import annotations

from packages.judges.base import BaseJudge
from packages.judges.schema_judge import SchemaOutputJudge
from packages.suites.base import BaseSuite


class SchemaOutputSuite(BaseSuite):
    """
    Orchestrates a schema_output evaluation run.

    Parameters
    ----------
    adapter:
        Configured adapter for the system under test.
    thresholds:
        Override default pass/fail thresholds for this suite.
    max_concurrency:
        Maximum number of cases evaluated in parallel.
    """

    SUITE_NAME = "schema_output"

    def _make_judge(self) -> BaseJudge:
        return SchemaOutputJudge()
