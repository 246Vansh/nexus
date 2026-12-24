"""Celery application. Phase 1 has no tasks and an empty beat schedule.

Worker engines, task base classes and the outbox belong to Phase 2 (ADR-005).
"""

from celery import Celery

from nexus.platform.config.settings import get_settings

app = Celery("nexus", broker=str(get_settings().redis_url))
app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    timezone="UTC",
    beat_schedule={},
)
