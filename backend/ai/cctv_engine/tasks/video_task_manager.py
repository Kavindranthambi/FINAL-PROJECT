"""
VideoTaskManager - runs the CCTV pipeline asynchronously.

Two processing backends are supported (settings.CCTV_PROCESSING_BACKEND):

* ``local``   - an in-process ThreadPoolExecutor. One job at a time per
                worker; each job owns a private DB session and a
                PipelineControl so an operator can cancel/pause/resume.
* ``celery``  - forwards the job to the Celery worker (redis broker),
                whose task lives in ``backend/tasks/video_tasks.py``;
                control signals are written to two control flags:
                ``cctv:cancel:{id}`` and ``cctv:pause:{id}``.

The DB row ``videos.processing_status`` is the single source of truth
for UI state; the manager only supplies cooperative control.

This module owns the engine wiring (FaceService + pipeline) and is the
only place that knows about FastAPI sessions.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, Optional

from backend.ai.cctv_engine.services.cctv_pipeline import (
    CCTVPipeline,
    PipelineControl,
)
from backend.ai.cctv_engine.tracking.bytetrack import ByteTrackTracker
from backend.ai.cctv_engine.sampling.smart_sampler import SmartFrameSampler
from backend.config.config import settings
from backend.database.session import SessionLocal
from backend.utils.logger import logger


@dataclass
class RunningJob:
    video_id: int
    control: PipelineControl
    thread: Optional[threading.Thread] = None
    stage: str = "queued"
    progress: float = 0.0
    message: Optional[str] = None


class VideoTaskManager:
    """Singleton coordinator of async CCTV processing jobs."""

    _instance: Optional["VideoTaskManager"] = None

    def __new__(cls) -> "VideoTaskManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init()
        return cls._instance

    @classmethod
    def get_instance(cls) -> "VideoTaskManager":
        return cls()

    def _init(self) -> None:
        self._lock = threading.Lock()
        self._jobs: Dict[int, RunningJob] = {}
        self._pool = ThreadPoolExecutor(
            max_workers=settings.CCTV_WORKERS if hasattr(settings, "CCTV_WORKERS") else 1,
            thread_name_prefix="cctv-worker",
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _backend() -> str:
        return (settings.CCTV_PROCESSING_BACKEND or "local").lower()

    def start(self, video_id: int) -> bool:
        if self._backend() == "celery":
            return self._start_celery(video_id)
        return self._start_local(video_id)

    def _start_local(self, video_id: int) -> bool:
        with self._lock:
            existing = self._jobs.get(video_id)
            if existing and existing.thread and existing.thread.is_alive():
                return False
            job = RunningJob(video_id=video_id, control=PipelineControl())
            self._jobs[video_id] = job
        future = self._pool.submit(self._run_local, video_id)
        future.add_done_callback(lambda f, v=video_id: self._on_done(v, f))
        logger.info("cctv.task | start local | video=%d", video_id)
        return True

    def _start_celery(self, video_id: int) -> bool:
        from backend.tasks.video_tasks import process_video_task
        process_video_task.delay(video_id)
        logger.info("cctv.task | start celery | video=%d", video_id)
        return True

    # ------------------------------------------------------------------
    def _run_local(self, video_id: int) -> None:
        job = self._jobs.get(video_id)
        control = job.control if job else PipelineControl()
        session = SessionLocal()
        try:
            from backend.ai.face_engine.services.face_service import FaceService
            from backend.repositories.cctv_repository import CCTVRepository

            CCTVRepository(session).delete_analysis(video_id)
            session.commit()

            face_service = FaceService()
            sampler = SmartFrameSampler(
                sampling_interval=settings.CCTV_SAMPLING_INTERVAL,
                scene_change_threshold=settings.CCTV_SCENE_CHANGE_THRESHOLD,
            )
            tracker = ByteTrackTracker(
                max_missed=settings.CCTV_TRACK_MAX_MISSED,
                iou_threshold=settings.CCTV_TRACK_IOU_THRESHOLD,
            )
            pipeline = CCTVPipeline(
                db=session,
                face_service=face_service,
                sampler=sampler,
                tracker=tracker,
                control=control,
            )
            pipeline.process(video_id, progress=self._progress_cb(video_id))
        except Exception as exc:
            logger.error("cctv.task | video=%d failed: %s", video_id, exc)
            try:
                repo_boot = SessionLocal()
                from backend.repositories.cctv_repository import CCTVRepository
                CCTVRepository(repo_boot).update_processing(video_id, "failed", error=str(exc))
                repo_boot.close()
            except Exception:
                pass
        finally:
            session.close()

    def _progress_cb(self, video_id: int):
        def _cb(stage: str, pct: float):
            job = self._jobs.get(video_id)
            if job:
                job.stage = stage
                job.progress = pct
        return _cb

    def _on_done(self, video_id: int, future) -> None:
        with self._lock:
            self._jobs.pop(video_id, None)
        try:
            future.result()
        except Exception as exc:
            logger.error("cctv.task | video=%d crashed: %s", video_id, exc)

    # ------------------------------------------------------------------
    # control
    # ------------------------------------------------------------------
    def status(self, video_id: int) -> Optional[dict]:
        with self._lock:
            job = self._jobs.get(video_id)
        if job is None:
            return None
        return {
            "video_id": video_id,
            "running": bool(job.thread and job.thread.is_alive()),
            "stage": job.stage,
            "progress": job.progress,
            "paused": job.control.paused,
            "cancel_requested": job.control.cancel_requested,
        }

    def cancel(self, video_id: int) -> bool:
        if self._backend() == "celery":
            from backend.tasks.video_tasks import cancel_video_task
            cancel_video_task.delay(video_id)
            return True
        with self._lock:
            job = self._jobs.get(video_id)
        if job is None:
            self._flag_cancel_celery(video_id)
            return False
        job.control.cancel_requested = True
        logger.info("cctv.task | cancel requested | video=%d", video_id)
        return True

    def pause(self, video_id: int) -> bool:
        if self._backend() == "celery":
            from backend.ai.cctv_engine.tasks.control import flag_pause
            flag_pause(video_id, True)
            return True
        with self._lock:
            job = self._jobs.get(video_id)
        if job is None:
            return False
        job.control.paused = True
        logger.info("cctv.task | paused | video=%d", video_id)
        return True

    def resume(self, video_id: int) -> bool:
        if self._backend() == "celery":
            from backend.ai.cctv_engine.tasks.control import flag_pause
            flag_pause(video_id, False)
            return True
        with self._lock:
            job = self._jobs.get(video_id)
        if job is None:
            return False
        job.control.paused = False
        logger.info("cctv.task | resumed | video=%d", video_id)
        return True

    @staticmethod
    def _flag_cancel_celery(video_id: int) -> None:
        try:
            from backend.ai.cctv_engine.tasks.control import flag_cancel
            flag_cancel(video_id, True)
        except Exception:
            pass