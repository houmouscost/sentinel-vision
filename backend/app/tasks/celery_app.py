"""Celery application configuration.

Defines a single shared :class:`celery.Celery` instance backed by Redis
and tunes serialization, retries, and task time limits.
"""
from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.config import settings

celery_app: Celery = Celery(
    "sentinel_vision",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.detection_tasks",
        "app.tasks.recording_tasks",
    ],
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Reliability
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Visibility / results
    result_expires=60 * 60 * 24,  # 24h
    task_track_started=True,
    # Limits (override per-task when needed)
    task_soft_time_limit=300,
    task_time_limit=360,
    # Concurrency tuning
    worker_max_tasks_per_child=200,
    # Beat schedule (cleanup + periodic reports)
    beat_schedule={
        "cleanup-old-recordings": {
            "task": "app.tasks.recording_tasks.cleanup_old",
            "schedule": crontab(minute=0, hour=3),  # daily 03:00 UTC
        },
        "generate-daily-report": {
            "task": "app.tasks.detection_tasks.generate_daily_report",
            "schedule": crontab(minute=30, hour=6),  # daily 06:30 UTC
        },
    },
)


def get_celery() -> Celery:
    """Return the shared Celery application instance."""
    return celery_app


__all__ = ["celery_app", "get_celery"]
