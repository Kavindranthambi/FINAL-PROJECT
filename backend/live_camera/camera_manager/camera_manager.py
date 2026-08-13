"""
CameraManager - registry and lifecycle controller for camera workers.

One CameraWorker per camera, keyed by camera id. Starting, stopping,
status, and frame access are delegated to the owning worker, so multiple
cameras run fully independent pipelines.
"""
from __future__ import annotations

import threading
from typing import Dict, List, Optional

from backend.database.session import SessionLocal
from backend.live_camera.camera_manager.camera_worker import CameraWorker
from backend.live_camera.camera_sources.base import CameraSource
from backend.live_camera.credentials.security import decrypt_credentials
from backend.repositories.live_repository import CameraRepository
from backend.utils.exceptions import (
    CameraAlreadyInUseError,
    CameraDisabledError,
    CameraNotFoundError,
)
from backend.utils.logger import logger


class CameraManager:
    """Singleton coordinator of live camera workers."""

    _instance: Optional["CameraManager"] = None

    def __new__(cls) -> "CameraManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init()
        return cls._instance

    @classmethod
    def get_instance(cls) -> "CameraManager":
        return cls()

    def _init(self) -> None:
        self._lock = threading.Lock()
        self._workers: Dict[int, CameraWorker] = {}

    # ------------------------------------------------------------------
    def _load_camera(self, camera_id: int) -> dict:
        db = SessionLocal()
        try:
            camera = CameraRepository(db).get_by_id(camera_id)
        finally:
            db.close()
        if camera is None:
            raise CameraNotFoundError(f"Camera {camera_id} not found")
        data = camera.to_dict()
        username, password = decrypt_credentials(camera.password_enc)
        data["username"] = username
        data["password"] = password
        return data

    def _worker_for(self, camera_id: int) -> Optional[CameraWorker]:
        with self._lock:
            return self._workers.get(camera_id)

    # ------------------------------------------------------------------
    def start(self, camera_id: int) -> dict:
        camera = self._load_camera(camera_id)
        if not camera.get("enabled", True):
            raise CameraDisabledError(f"Camera {camera_id} is disabled")
        existing = self._worker_for(camera_id)
        if existing is not None:
            if existing.status()["running"]:
                raise CameraAlreadyInUseError(
                    f"Camera {camera_id} is already running"
                )
            self._stop_worker(camera_id)
        source = self._build_source(camera)
        worker = CameraWorker(camera, source)
        with self._lock:
            self._workers[camera_id] = worker
        worker.start()
        logger.info("live.manager | started | camera=%d", camera_id)
        return worker.status()

    def stop(self, camera_id: int) -> bool:
        worker = self._worker_for(camera_id)
        if worker is None:
            return False
        self._stop_worker(camera_id)
        logger.info("live.manager | stopped | camera=%d", camera_id)
        return True

    def _stop_worker(self, camera_id: int) -> None:
        worker = self._workers.pop(camera_id, None)
        if worker is not None:
            worker.stop()

    def _build_source(self, camera: dict) -> CameraSource:
        from backend.live_camera.camera_sources.demo_camera import create_source
        return create_source(camera)

    # ------------------------------------------------------------------
    def status(self, camera_id: int) -> Optional[dict]:
        worker = self._worker_for(camera_id)
        return worker.status() if worker else None

    def statuses(self) -> List[dict]:
        with self._lock:
            workers = list(self._workers.values())
        return [w.status() for w in workers]

    def latest_annotated(self, camera_id: int):
        worker = self._worker_for(camera_id)
        return worker.latest_annotated() if worker else None

    # ------------------------------------------------------------------
    def shutdown_all(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for worker in workers:
            try:
                worker.stop()
            except Exception:
                pass
        logger.info("live.manager | shutdown complete | workers=%d", len(workers))