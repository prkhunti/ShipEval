"""
Celery application entry-point for the SentinelEval worker.

Start with:
    celery -A apps.worker.main worker --loglevel=info
"""

from celery import Celery

from apps.worker.config import settings
from apps.worker.tasks import eval_run as _eval_run  # noqa: F401

app = Celery("sentinel-worker")

app.conf.update(
    broker_url=settings.redis_url,
    result_backend=settings.redis_url,
    task_serializer=settings.celery_task_serializer,
    result_serializer=settings.celery_result_serializer,
    accept_content=settings.celery_accept_content,
    timezone=settings.celery_timezone,
    enable_utc=True,
    # Acknowledge tasks only after they complete (not on receipt)
    task_acks_late=True,
    # Discard tasks that failed all retries rather than requeueing indefinitely
    task_reject_on_worker_lost=True,
)
