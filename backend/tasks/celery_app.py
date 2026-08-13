"""Celery application for the THIRD EYE backend (Sprint 4 CCTV tasks)."""
from __future__ import annotations

from celery import Celery  # type: ignore

from backend.config.config import settings

celery_app = Celery(
    "third_eye",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["backend.tasks.video_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)