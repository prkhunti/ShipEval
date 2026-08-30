"""
Abstract base class for all eval suite orchestrators.

All suites share the same execution loop:
  1. For each case, call the adapter.
  2. Pass the AdapterResponse to the judge.
  3. Wrap the JudgeResult in CaseMetrics.
  4. Aggregate all CaseMetrics → AggregatedResult.

Subclasses only need to declare SUITE_NAME and implement _make_judge().
Adapter errors short-circuit to JudgeResult.error without calling the judge.
Cases are evaluated concurrently, bounded by max_concurrency.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod

from packages.adapters.base import AdapterResponse, BaseAdapter
from packages.datasets.models import Case, Dataset
from packages.judges.base import BaseJudge, JudgeResult
from packages.scoring.aggregator import AggregatedResult, SuiteAggregator
from packages.scoring.metrics import CaseMetrics
from packages.scoring.thresholds import SuiteThresholds

logger = logging.getLogger(__name__)


class BaseSuite(ABC):
    """
    Abstract suite orchestrator.

    Parameters
    ----------
    adapter:
        Configured adapter for the system under test.
    thresholds:
        Override default pass/fail thresholds. Falls back to the suite's
        defaults from ``packages.scoring.thresholds`` when None.
    max_concurrency:
        Maximum number of cases evaluated simultaneously.
    """

    #: Subclasses must set this to the suite name string.
    SUITE_NAME: str

    def __init__(
        self,
        adapter: BaseAdapter,
        thresholds: SuiteThresholds | None = None,
        max_concurrency: int = 10,
    ) -> None:
        self._adapter = adapter
        self._judge = self._make_judge()
        self._aggregator = SuiteAggregator(self.SUITE_NAME, thresholds)
        self._semaphore = asyncio.Semaphore(max_concurrency)

    @abstractmethod
    def _make_judge(self) -> BaseJudge:
        """Return the judge instance for this suite."""

    # ── Public API ────────────────────────────────────────────────────────────

    async def run(self, dataset: Dataset) -> AggregatedResult:
        """Evaluate all cases concurrently and return an AggregatedResult."""
        logger.info(
            "%s: starting run on dataset=%s (%d cases)",
            self.__class__.__name__,
            dataset.name,
            dataset.case_count,
        )

        tasks = [self._run_case(case) for case in dataset.cases]
        case_metrics: list[CaseMetrics] = await asyncio.gather(*tasks)

        result = self._aggregator.aggregate(case_metrics)

        logger.info(
            "%s: done — gate_passed=%s mean_score=%.3f pass_rate=%.1f%%",
            self.__class__.__name__,
            result.gate_passed,
            result.metrics.mean_score,
            result.metrics.pass_rate * 100,
        )

        return result

    async def run_case(self, case: Case) -> CaseMetrics:
        """Evaluate a single case. Useful for interactive debugging."""
        return await self._run_case(case)

    # ── Internals ─────────────────────────────────────────────────────────────

    async def _run_case(self, case: Case) -> CaseMetrics:
        async with self._semaphore:
            response = await self._call_adapter(case)
            result = await self._call_judge(case, response)
            metrics = CaseMetrics.from_result(case, response, result)
            self._log_case(metrics)
            return metrics

    async def _call_adapter(self, case: Case) -> AdapterResponse:
        try:
            return await self._adapter.run(case)
        except Exception as exc:
            logger.error(
                "%s: adapter error on case %s: %s",
                self.__class__.__name__,
                case.id,
                exc,
            )
            return AdapterResponse.from_error(
                case_id=case.id,
                suite=self.SUITE_NAME,
                error=str(exc),
            )

    async def _call_judge(self, case: Case, response: AdapterResponse) -> JudgeResult:
        if response.failed:
            return JudgeResult.error(
                case_id=case.id,
                judge_type=self._judge.judge_type,
                msg=f"Adapter error — skipping judge: {response.error}",
            )
        return await self._judge.judge(case, response)

    @staticmethod
    def _log_case(m: CaseMetrics) -> None:
        level = logging.WARNING if m.failed or m.judge_error else logging.DEBUG
        logger.log(
            level,
            "case=%s verdict=%s score=%.3f latency=%.0fms",
            m.case_id,
            m.verdict,
            m.score,
            m.latency_ms,
        )
