"""
CameraWorker - one independent processing pipeline per camera.

Owns the FrameCapture (transport thread), the FrameProcessor (AI
pipeline), a dedicated DB session, and the session record lifecycle.
Each camera runs its own worker instance: there is no shared global
camera object (architectural rule 16).
"""
from __future__ import annotations

import threading
import time
from typing import Dict, Optional

from backend.config.config import settings
from backend.database.session import SessionLocal
from backend.live_camera.capture.frame_capture import FrameCapture
from backend.live_camera.camera_sources.base import CameraSource
from backend.live_camera.detection.frame_processor import FrameProcessor
from backend.live_camera.monitoring.performance_monitor import PerformanceMonitor
from backend.live_camera.websocket.ws_manager import WebSocketManager
from backend.repositories.live_repository import (
    CameraRepository,
    CameraSessionRepository,
)
from backend.utils.logger import logger

STATUS_STARTING = "starting"
STATUS_RUNNING = "running"
STATUS_RECONNECTING = "reconnecting"
STATUS_OFFLINE = "offline"
STATUS_STOPPING = "stopping"
STATUS_STOPPED = "stopped"
STATUS_ERROR = "error"


class CameraWorker:
    """Runs the live pipeline for a single camera in its own thread."""

    def __init__(self, camera: dict, source: CameraSource):
        self.camera = camera
        self.camera_id = int(camera["id"])
        self.source = source
        self.ws = WebSocketManager.get_instance()
        self.monitor = PerformanceMonitor()

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._status = STATUS_STARTING
        self._session_id: Optional[int] = None
        self._connected_since: Optional[float] = None
        self._error: Optional[str] = None
        self._last_inference = 0.0
        self._last_heartbeat = 0.0
        self._last_db_flush = 0.0
        self._last_attempts: Optional[int] = None

        self.capture: Optional[FrameCapture] = None
        self.processor: Optional[FrameProcessor] = None

    # ------------------------------------------------------------------
    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._status = STATUS_STARTING
        self._thread = threading.Thread(
            target=self._run, name=f"live-camera-{self.camera_id}", daemon=True
        )
        self._thread.start()
        logger.info("live.worker | starting | camera=%d", self.camera_id)

    def stop(self) -> None:
        with self._lock:
            self._status = STATUS_STOPPING
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=8.0)
            self._thread = None
        logger.info("live.worker | stopped | camera=%d", self.camera_id)

    # ------------------------------------------------------------------
    def _run(self) -> None:
        db = SessionLocal()
        try:
            self._begin_session(db)
            self.capture = FrameCapture(
                self.source,
                target_fps=self.camera.get("fps") or settings.LIVE_FPS_TARGET,
            )
            self.capture.start()
            self.processor = FrameProcessor(
                db=db,
                camera_id=self.camera_id,
                session_id=self._session_id,
                face_service=self._face_service(),
                ws_manager=self.ws,
            )
            self._set_status(STATUS_RUNNING, None)
            self._connected_since = time.time()
            self._publish_camera_status()

            interval = settings.LIVE_INFERENCE_INTERVAL
            while not self._stop_event.is_set():
                ok, frame = self.capture.latest_frame(timeout=0.5)
                now = time.time()
                if ok and frame is not None and (now - self._last_inference) >= interval:
                    result = self.processor.process(frame, now)
                    self._last_inference = now
                    self.monitor.record_tick(
                        inference_ms=result.processed_ms,
                        embedding_ms=0.0,
                        search_ms=0.0,
                        process_ms=result.processed_ms,
                    )
                self._handle_connectivity()
                self._flush_session(db)
                if now - self._last_heartbeat >= settings.LIVE_WS_HEARTBEAT:
                    self._last_heartbeat = now
                    self._publish_camera_status()
                time.sleep(0.02)
        except Exception as exc:
            logger.exception("live.worker | camera=%d crashed", self.camera_id)
            self._set_status(STATUS_ERROR, str(exc))
            self._end_session(db, error=str(exc))
        finally:
            self._cleanup(db)

    @staticmethod
    def _face_service():
        from backend.ai.face_engine.services.face_service import FaceService
        return FaceService()

    # ------------------------------------------------------------------
    def _handle_connectivity(self) -> None:
        if self.capture is None:
            return
        stats = self.capture.stats()
        attempts = stats.get("reconnect_attempts", 0)
        if self._last_attempts is not None and attempts > self._last_attempts:
            self._set_status(STATUS_RECONNECTING, None)
            self.monitor.record_reconnect()
            self._publish_camera_status()
        self._last_attempts = attempts
        if not stats.get("connected") and self._status in (
            STATUS_RUNNING, STATUS_RECONNECTING
        ):
            self._set_status(STATUS_OFFLINE, "Camera unreachable")
            self._publish_camera_status()
            self._persist_offline()

    def _persist_offline(self) -> None:
        try:
            db = SessionLocal()
            try:
                CameraRepository(db).set_status(
                    self.camera_id, "offline", "Camera unreachable"
                )
            finally:
                db.close()
        except Exception:
            pass

    # ------------------------------------------------------------------
    def _begin_session(self, db) -> None:
        repo = CameraSessionRepository(db)
        session = repo.start_session(self.camera_id)
        self._session_id = session.id
        CameraRepository(db).set_status(self.camera_id, "online")
        logger.info("live.worker | session started | camera=%d session=%d",
                    self.camera_id, self._session_id)

    def _flush_session(self, db) -> None:
        now = time.time()
        if now - self._last_db_flush < 5.0 or self.processor is None:
            return
        self._last_db_flush = now
        try:
            stats = self.capture.stats()
            repo = CameraSessionRepository(db)
            session = repo.get_by_id(self._session_id)
            if session is not None:
                session.frames_processed = self.processor.frame_number
                session.frames_dropped = stats.get("frames_dropped", 0)
                session.fps = self.monitor.snapshot().get("fps")
                db.commit()
        except Exception:
            db.rollback()

    def _end_session(self, db, error: Optional[str] = None) -> None:
        try:
            if self.processor is not None:
                self.processor.shutdown(time.time())
            if self._session_id is not None:
                stats = self.capture.stats() if self.capture else {}
                CameraSessionRepository(db).end_session(
                    self._session_id,
                    fps=self.monitor.snapshot().get("fps"),
                    frames_processed=self.processor.frame_number
                    if self.processor else 0,
                    frames_dropped=stats.get("frames_dropped", 0),
                    status=STATUS_ERROR if error else "ended",
                    error=error,
                )
        except Exception:
            db.rollback()

    def _cleanup(self, db) -> None:
        try:
            if self.capture is not None:
                self.capture.stop()
            self._set_status(
                STATUS_STOPPED if not self._error else STATUS_ERROR, self._error
            )
            self._publish_camera_status()
        finally:
            db.close()

    # ------------------------------------------------------------------
    def _set_status(self, status: str, error: Optional[str]) -> None:
        with self._lock:
            self._status = status
            self._error = error
            if status == STATUS_OFFLINE:
                self._connected_since = None

    def _publish_camera_status(self) -> None:
        self.ws.broadcast(self.camera_id, {
            "type": "camera_status",
            "camera_id": self.camera_id,
            "status": self._status,
            "reconnect_attempts": self.monitor.snapshot().get(
                "reconnect_attempts", 0
            ),
        })

    # ------------------------------------------------------------------
    def status(self) -> dict:
        snap = self.monitor.snapshot()
        with self._lock:
            status = self._status
            error = self._error
        counts = {
            "detection_count": self.processor.detection_count if self.processor else 0,
            "track_count": len(self.processor.track_pk_map) if self.processor else 0,
            "face_count": self.processor.face_count if self.processor else 0,
            "match_count": self.processor.match_count if self.processor else 0,
            "alert_count": self.processor.alert_count if self.processor else 0,
        }
        return {
            "camera_id": self.camera_id,
            "camera_name": self.camera.get("name"),
            "status": status,
            "running": bool(self._thread and self._thread.is_alive()),
            "connected": bool(
                self.capture and self.capture.is_connected()
            ) and status == STATUS_RUNNING,
            "session_id": self._session_id,
            "fps": snap.get("fps"),
            "target_fps": self.camera.get("fps") or settings.LIVE_FPS_TARGET,
            "latency_ms": snap.get("latency_ms"),
            "frames_processed": snap.get("frames_processed", 0),
            "frames_dropped": snap.get("frames_dropped", 0),
            "connected_since": self._connected_since,
            "reconnect_attempts": snap.get("reconnect_attempts", 0),
            "error": error,
            **counts,
        }

    def latest_annotated(self):
        return self.processor.latest_annotated if self.processor else None