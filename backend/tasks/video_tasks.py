"""Celery tasks wrapping the reusable CCTV pipeline (Sprint 4).

Run the worker with::

    celery -A backend.tasks.celery_app worker --loglevel=info

Used only when ``CCTV_PROCESSING_BACKEND=celery``; otherwise the local
ThreadPoolExecutor in ``VideoTaskManager`` drives the same pipeline.
"""
from __future__ import annotations

import time

from backend.ai.cctv_engine.services.cctv_pipeline import (
    CCTVPipeline,
    PipelineControl,
)
from backend.ai.cctv_engine.tasks.control import (
    cancel_flag,
    clear_flags,
    pause_flag,
)
from backend.config.config import settings
from backend.database.session import SessionLocal
from backend.tasks.celery_app import celery_app
from backend.utils.logger import logger


class _RedisControl(PipelineControl):
    """PipelineControl that consults the shared Redis control flags."""

    def __init__(self, video_id: int):
        super().__init__()
        self._video_id = video_id

    def checkpoint(self) -> None:
        if cancel_flag(self._video_id):
            self.cancel_requested = True
        self.paused = pause_flag(self._video_id)
        super().checkpoint()


@celery_app.task(name="cctv.process_video")
def process_video_task(video_id: int) -> dict:
    session = SessionLocal()
    control = _RedisControl(video_id)
    try:
        from backend.ai.face_engine.services.face_service import FaceService
        from backend.ai.cctv_engine.sampling.smart_sampler import SmartFrameSampler
        from backend.ai.cctv_engine.tracking.bytetrack import ByteTrackTracker

        pipeline = CCTVPipeline(
            db=session,
            face_service=FaceService(),
            sampler=SmartFrameSampler(
                sampling_interval=settings.CCTV_SAMPLING_INTERVAL,
                scene_change_threshold=settings.CCTV_SCENE_CHANGE_THRESHOLD,
            ),
            tracker=ByteTrackTracker(
                max_missed=settings.CCTV_TRACK_MAX_MISSED,
                iou_threshold=settings.CCTV_TRACK_IOU_THRESHOLD,
            ),
            control=control,
        )
        report = pipeline.process(video_id, progress=_progress_cb(video_id))
        return {"success": True, **report.to_dict()}
    except Exception as exc:
        logger.error("celery cctv.process_video | video=%d failed: %s", video_id, exc)
        return {"success": False, "video_id": video_id, "error": str(exc)}
    finally:
        clear_flags(video_id)
        session.close()


def _progress_cb(video_id: int):
    def _cb(stage: str, pct: float):
        if stage in ("detect", "track", "select", "persist"):
            time.sleep(0)
        logger.debug("celery cctv.progress | video=%d | %s=%.1f%%", video_id, stage, pct)
    return _cb


@celery_app.task(name="cctv.cancel_video")
def cancel_video_task(video_id: int) -> None:
    from backend.ai.cctv_engine.tasks.control import flag_cancel
    flag_cancel(video_id, True)


@celery_app.task(name="cctv.pause_video")
def pause_video_task(video_id: int, paused: bool) -> None:
    from backend.ai.cctv_engine.tasks.control import flag_pause
    flag_pause(video_id, paused)