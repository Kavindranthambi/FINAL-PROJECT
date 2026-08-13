"""Control-flag helpers shared by the Celery worker and the API layer.

Celery workers are stateless processes, so cancel/pause requests are
propagated through per-job Redis flags:

* ``cctv:cancel:{video_id}``   -> 1 asks the worker to abort the job
* ``cctv:pause:{video_id}``    -> 1 pauses, 0 resumes

The local backend stores these flags in PipelineControl instead and
never touches Redis.
"""
from __future__ import annotations

from backend.config.config import settings


def _client():
    import redis  # lazy: heavy only needed for the celery backend
    return redis.Redis.from_url(settings.CELERY_BROKER_URL, decode_responses=True)


def flag_cancel(video_id: int, value: bool = True) -> None:
    _client().set(f"cctv:cancel:{video_id}", "1" if value else "0")


def flag_pause(video_id: int, value: bool = True) -> None:
    _client().set(f"cctv:pause:{video_id}", "1" if value else "0")


def cancel_flag(video_id: int) -> bool:
    return _client().get(f"cctv:cancel:{video_id}") == "1"


def pause_flag(video_id: int) -> bool:
    return _client().get(f"cctv:pause:{video_id}") == "1"


def clear_flags(video_id: int) -> None:
    client = _client()
    client.delete(f"cctv:cancel:{video_id}", f"cctv:pause:{video_id}")