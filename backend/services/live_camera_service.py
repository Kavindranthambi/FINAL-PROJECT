"""
LiveCameraService - HTTP service layer for the Live Camera Monitoring
Engine (Sprint 5).

Handles camera CRUD, connection diagnostics, start/stop, runtime status,
detections, matches, alerts and alert review. All AI work happens inside
CameraWorker threads managed by the CameraManager; this service only
orchestrates and queries.
"""
from __future__ import annotations

import time
from typing import List, Optional

import cv2
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.config.config import settings
from backend.live_camera.camera_manager.camera_manager import CameraManager
from backend.live_camera.camera_sources.base import CameraSource
from backend.live_camera.camera_sources.demo_camera import create_source
from backend.live_camera.camera_sources.usb_camera import discover_usb_cameras
from backend.live_camera.credentials.security import (
    decrypt_credentials,
    encrypt_credentials,
)
from backend.live_camera.utils.live_paths import static_face_url
from backend.models.live_camera import (
    CAMERA_STATUS_DISABLED,
    CameraRecord,
)
from backend.repositories.activity_repository import ActivityRepository
from backend.repositories.live_repository import (
    AlertRepository,
    CameraRepository,
    CameraSessionRepository,
    LiveFaceRepository,
    LiveMatchRepository,
    LiveTrackRepository,
)
from backend.utils.exceptions import (
    CameraAlreadyInUseError,
    CameraDisabledError,
    CameraNotFoundError,
    DomainException,
    UnsupportedCameraError,
)
from backend.utils.logger import logger


class LiveCameraService:
    def __init__(self, db: Session):
        self.db = db
        self.camera_repo = CameraRepository(db)
        self.session_repo = CameraSessionRepository(db)
        self.track_repo = LiveTrackRepository(db)
        self.face_repo = LiveFaceRepository(db)
        self.match_repo = LiveMatchRepository(db)
        self.alert_repo = AlertRepository(db)
        self.activity_repo = ActivityRepository(db)
        self.manager = CameraManager.get_instance()

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def create_camera(self, data: dict, user_id: int) -> CameraRecord:
        camera = self.camera_repo.get_by_name(data["name"])
        if camera is not None:
            raise DomainException(
                f"A camera named '{data['name']}' already exists", 409
            )
        record = self.camera_repo.create({
            "name": data["name"],
            "type": data["type"],
            "source": data["source"],
            "username": data.get("username"),
            "password_enc": encrypt_credentials(
                data.get("username") or "", data.get("password") or ""
            ) if data.get("password") else None,
            "location": data.get("location"),
            "resolution": data.get("resolution"),
            "fps": data.get("fps"),
            "status": CAMERA_STATUS_DISABLED,
            "enabled": data.get("enabled", True),
        })
        try:
            self.activity_repo.log_activity(
                user_id=user_id, action="CAMERA_CREATED",
                details=f"camera={record.id} name={record.name} type={record.type}",
            )
        except Exception:
            pass
        return record

    def update_camera(self, camera_id: int, data: dict, user_id: int) -> CameraRecord:
        camera = self._get_camera(camera_id)
        patch = {}
        for field in ("name", "type", "source", "username", "location",
                      "resolution", "fps", "enabled"):
            if field in data and data[field] is not None:
                patch[field] = data[field]
        if "password" in data and data["password"]:
            patch["password_enc"] = encrypt_credentials(
                data.get("username") or camera.username or "",
                data["password"],
            )
        if "fps" in patch:
            patch["fps"] = int(patch["fps"]) if patch["fps"] else None
        if patch.get("type") != camera.type and self.manager.status(camera_id):
            raise CameraAlreadyInUseError(
                f"Camera {camera_id} must be stopped before changing its type"
            )
        updated = self.camera_repo.update(camera, patch)
        try:
            self.activity_repo.log_activity(
                user_id=user_id, action="CAMERA_UPDATED",
                details=f"camera={camera_id} fields={','.join(patch.keys())}",
            )
        except Exception:
            pass
        return updated

    def delete_camera(self, camera_id: int, user_id: int) -> None:
        self._get_camera(camera_id)
        if self.manager.status(camera_id):
            self.manager.stop(camera_id)
        self.camera_repo.delete(camera_id)
        try:
            self.activity_repo.log_activity(
                user_id=user_id, action="CAMERA_DELETED",
                details=f"camera={camera_id}",
            )
        except Exception:
            pass

    def list_cameras(self, page: int = 1, size: int = 100) -> dict:
        result = self.camera_repo.list_all(page, size)
        return {"total": result["total"], "items": result["items"]}

    def get_camera(self, camera_id: int) -> CameraRecord:
        return self._get_camera(camera_id)

    def _get_camera(self, camera_id: int) -> CameraRecord:
        camera = self.camera_repo.get_by_id(camera_id)
        if camera is None:
            raise CameraNotFoundError(f"Camera {camera_id} not found")
        return camera

    def discover_usb(self) -> List[dict]:
        return discover_usb_cameras()

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------
    def test_connection(self, camera_id: int) -> dict:
        camera = self._get_camera(camera_id)
        username, password = decrypt_credentials(camera.password_enc)
        data = camera.to_dict()
        data["username"] = username
        data["password"] = password
        try:
            source = create_source(data)
        except UnsupportedCameraError:
            raise
        return self._diagnose(source, camera_id)

    @staticmethod
    def _diagnose(source: CameraSource, camera_id: int) -> dict:
        base = {
            "camera_id": camera_id,
            "camera_available": False,
            "stream_opened": False,
            "frame_received": False,
            "resolution": None,
            "width": None,
            "height": None,
            "fps": None,
            "latency_ms": None,
            "frame_drop_rate": None,
            "frames_read": 0,
            "error_code": None,
            "error_message": None,
            "ok": False,
        }
        try:
            opened = source.open()
        except DomainException as exc:
            base.update(error_code=getattr(exc, "code", "CAMERA_ERROR"),
                        error_message=exc.message)
            return base
        base["camera_available"] = True
        base["stream_opened"] = opened
        base["width"] = source.width
        base["height"] = source.height
        if source.width and source.height:
            base["resolution"] = f"{source.width}x{source.height}"
        try:
            start = time.time()
            reads = 0
            fails = 0
            first_ts = None
            while reads < 15:
                ok, frame = source.read()
                if not ok or frame is None:
                    fails += 1
                    if first_ts is None and reads >= 5 and fails >= 3:
                        break
                    continue
                reads += 1
                if first_ts is None:
                    first_ts = time.time()
                time.sleep(0.02)
            base["frames_read"] = reads
            base["frame_received"] = reads > 0
            elapsed = time.time() - (first_ts or start)
            if reads >= 2:
                base["fps"] = round(reads / max(elapsed, 1e-6), 1)
                base["latency_ms"] = round(1000.0 / max(base["fps"], 0.1), 1)
            total = reads + fails
            base["frame_drop_rate"] = round(fails / max(total, 1), 4)
            base["ok"] = base["frame_received"]
            if not base["frame_received"]:
                base.update(error_code="FRAME_READ_FAILED",
                            error_message="No frames could be read from the stream")
        finally:
            source.release()
        return base

    # ------------------------------------------------------------------
    # Runtime control
    # ------------------------------------------------------------------
    def start(self, camera_id: int, user_id: int) -> dict:
        status = self.manager.start(camera_id)
        try:
            self.activity_repo.log_activity(
                user_id=user_id, action="CAMERA_STARTED",
                details=f"camera={camera_id}",
            )
        except Exception:
            pass
        return status

    def stop(self, camera_id: int, user_id: int) -> dict:
        stopped = self.manager.stop(camera_id)
        try:
            self.activity_repo.log_activity(
                user_id=user_id, action="CAMERA_STOPPED",
                details=f"camera={camera_id}",
            )
        except Exception:
            pass
        return {"camera_id": camera_id, "stopped": stopped}

    def status(self, camera_id: int) -> dict:
        camera = self._get_camera(camera_id)
        runtime = self.manager.status(camera_id)
        if runtime is None:
            return {
                "camera_id": camera_id,
                "camera_name": camera.name,
                "status": camera.status,
                "running": False,
                "connected": False,
                "target_fps": camera.fps or settings.LIVE_FPS_TARGET,
                "reconnect_attempts": 0,
            }
        return runtime

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def detections(self, camera_id: int, limit: int = 50) -> dict:
        self._get_camera(camera_id)
        runtime = self.manager.status(camera_id)
        faces = self.face_repo.list_for_camera(camera_id, limit)
        return {
            "camera_id": camera_id,
            "runtime": runtime,
            "total": len(faces),
            "items": [
                {
                    **face.to_dict(),
                    "snapshot_url": static_face_url(face.image_path),
                }
                for face in faces
            ],
        }

    def matches(self, camera_id: int, limit: int = 50) -> dict:
        self._get_camera(camera_id)
        matches = self.match_repo.list_for_camera(camera_id, limit)
        return {
            "camera_id": camera_id,
            "total": len(matches),
            "items": [m.to_dict() for m in matches],
        }

    def alerts(self, camera_id: Optional[int], status: Optional[str],
               page: int, size: int) -> dict:
        result = self.alert_repo.list_alerts(camera_id, status, page, size)
        items = [
            {
                **alert.to_dict(),
                "snapshot_url": static_face_url(alert.snapshot_path),
            }
            for alert in result["items"]
        ]
        return {"total": result["total"], "items": items}

    def review_alert(self, alert_id: int, decision: str, reviewer_id: int,
                     note: Optional[str]) -> dict:
        from backend.live_camera.alerts.alert_engine import AlertEngine
        engine = AlertEngine(self.alert_repo, self.activity_repo)
        alert = engine.review(alert_id, decision, reviewer_id, note)
        return {
            **alert.to_dict(),
            "snapshot_url": static_face_url(alert.snapshot_path),
        }

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------
    def stream_frames(self, camera_id: int, fps: Optional[int] = None) -> StreamingResponse:
        """MJPEG multipart stream of the live annotated camera frames."""
        interval = 1.0 / max(fps or settings.LIVE_STREAM_FPS, 1.0)

        def generate():
            while True:
                frame = self.manager.latest_annotated(camera_id)
                if frame is not None:
                    ok, buf = cv2.imencode(
                        ".jpg", frame,
                        [int(cv2.IMWRITE_JPEG_QUALITY), 80],
                    )
                    if ok:
                        yield (
                            b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                            + buf.tobytes() + b"\r\n"
                        )
                else:
                    yield self._placeholder_frame()
                time.sleep(interval)

        return StreamingResponse(
            generate(),
            media_type="multipart/x-mixed-replace; boundary=frame",
        )

    def snapshot(self, camera_id: int):
        frame = self.manager.latest_annotated(camera_id)
        if frame is not None:
            ok, buf = cv2.imencode(
                ".jpg", frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), 80],
            )
            if ok:
                return buf.tobytes()
        return b""

    @staticmethod
    def _placeholder_frame() -> bytes:
        import numpy as np
        img = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.putText(img, "NO SIGNAL", (70, 125),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (90, 90, 90), 2)
        ok, buf = cv2.imencode(".jpg", img)
        return (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
                + (buf.tobytes() if ok else b"") + b"\r\n")