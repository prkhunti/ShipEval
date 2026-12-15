"""Celery dispatch client used by the API process."""

from __future__ import annotations

from celery import Celery

from apps.api.config import settings

_celery = Celery("shipeval-api-dispatch", broker=settings.redis_url)


def dispatch_eval_run(run_id: str) -> str:
    """Dispatch an evaluation run and return its Celery task identifier."""
    result = _celery.send_task("eval_run.run_suite", args=[run_id])
    return str(result.id)
