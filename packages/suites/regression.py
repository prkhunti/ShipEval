"""
Regression comparison suite orchestrator.

RegressionSuite evaluates whether a model's current output is still
sufficiently similar to a known-good reference answer. It detects
regressions introduced by prompt changes, model version upgrades,
fine-tuning, or temperature drift.

The suite uses RegressionJudge (ROUGE-1 F1, deterministic, no API cost).
Cases are evaluated concurrently, bounded by max_concurrency.

Each case must supply:
  expected.reference_answer               — the gold reference string
  expected.semantic_similarity_threshold  — optional, default 0.5

Threshold defaults (from packages.scoring.thresholds):
  - min_mean_score:          0.70
  - min_pass_rate:           0.75
  - min_critical_pass_rate:  1.00
"""

from __future__ import annotations

from packages.judges.base import BaseJudge
from packages.judges.reference import RegressionJudge
from packages.suites.base import BaseSuite


class RegressionSuite(BaseSuite):
    """
    Orchestrates a regression comparison run.

    Parameters
    ----------
    adapter:
        Configured adapter for the system under test.
    thresholds:
        Override default pass/fail thresholds. Falls back to regression
        defaults (mean ≥ 0.70, pass_rate ≥ 0.75, critical_pass_rate = 1.0).
    max_concurrency:
        Maximum number of cases evaluated in parallel.
    """

    SUITE_NAME = "regression"

    def _make_judge(self) -> BaseJudge:
        return RegressionJudge()
