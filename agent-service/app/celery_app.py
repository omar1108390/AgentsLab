"""Celery configuration. Redis is both the broker (job queue) and the result backend.

Start a worker:
    celery -A app.celery_app worker --loglevel=info               (Linux / Docker)
    celery -A app.celery_app worker --loglevel=info --pool=solo   (Windows)
"""
from __future__ import annotations

from celery import Celery

from . import config

celery_app = Celery("dataonboard", broker=config.REDIS_URL, backend=config.REDIS_URL, include=["app.tasks"])

celery_app.conf.update(
    task_acks_late=True,                 # job leaves the queue only when finished...
    task_reject_on_worker_lost=True,     # ...and goes back to the queue if the worker dies
    worker_prefetch_multiplier=1,        # one job at a time per process: fair distribution across workers
    worker_concurrency=config.WORKER_CONCURRENCY,
    task_time_limit=config.TASK_TIME_LIMIT,             # hard kill of a stuck run
    task_soft_time_limit=max(config.TASK_TIME_LIMIT - 15, 30),  # lets the task report FAILED first
    task_track_started=True,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=config.RUN_TTL_SECONDS,
    broker_connection_retry_on_startup=True,
    task_default_queue="onboarding",
    # Redis visibility timeout must exceed the longest run, or the job would be redelivered
    broker_transport_options={"visibility_timeout": config.TASK_TIME_LIMIT * 2},
)
