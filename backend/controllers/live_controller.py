"""
Live Camera Controller - HTTP + WebSocket layer for the Live Camera
Monitoring Engine (Sprint 5).

Every route requires investigator (or higher) authentication. RTSP
credentials are never returned to clients and never logged. Video is
transported via MJPEG; metadata (stats, tracks, matches, alerts) flows
through the WebSocket endpoint.
"""
from __future__ import annotations

import asyncio
import json
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.database.session import get_db
from backend.live_camera.websocket.ws_manager import WebSocketManager
from backend.middleware.auth_middleware import get_current_user, require_investigator
from backend.models.user import User
from backend.schemas.live import (
    AlertListOut,
    AlertOut,
    AlertReviewIn,
    CameraCreate,
    CameraDiagnostics,
    CameraListOut,
    CameraOut,
    CameraStatusOut,
    CameraUpdate,
    UsbDeviceOut,
)
from backend.services.live_camera_service import LiveCameraService
from backend.utils.logger import logger


def _service(db: Session = Depends(get_db)) -> LiveCameraService:
    return LiveCameraService(db)


# ----------------------------------------------------------------------
# Camera router
# ----------------------------------------------------------------------
router = APIRouter(
    prefix="/cameras",
    tags=["Live Camera Monitoring"],
    dependencies=[Depends(require_investigator)],
)


@router.post("", response_model=CameraOut, status_code=201)
def create_camera(
    payload: CameraCreate,
    service: LiveCameraService = Depends(_service),
    current_user: User = Depends(require_investigator),
):
    return service.create_camera(payload.model_dump(), current_user.id)


@router.get("", response_model=CameraListOut)
def list_cameras(
    page: int = Query(1, ge=1),
    size: int = Query(100, ge=1, le=500),
    service: LiveCameraService = Depends(_service),
):
    return service.list_cameras(page, size)


@router.get("/discover", response_model=List[UsbDeviceOut])
def discover(
    service: LiveCameraService = Depends(_service),
):
    """Probe local USB device indexes (0..LIVE_USB_MAX_INDEX)."""
    return service.discover_usb()


@router.get("/{camera_id}", response_model=CameraOut)
def get_camera(camera_id: int, service: LiveCameraService = Depends(_service)):
    return service.get_camera(camera_id)


@router.put("/{camera_id}", response_model=CameraOut)
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    service: LiveCameraService = Depends(_service),
    current_user: User = Depends(require_investigator),
):
    return service.update_camera(camera_id, payload.model_dump(exclude_none=True),
                                 current_user.id)


@router.delete("/{camera_id}")
def delete_camera(
    camera_id: int,
    service: LiveCameraService = Depends(_service),
    current_user: User = Depends(require_investigator),
):
    service.delete_camera(camera_id, current_user.id)
    return {"camera_id": camera_id, "deleted": True}


@router.post("/{camera_id}/test", response_model=CameraDiagnostics)
def test_camera(camera_id: int, service: LiveCameraService = Depends(_service)):
    """Open the camera, read frames and report diagnostics (never starts AI)."""
    return service.test_connection(camera_id)


@router.post("/{camera_id}/start", response_model=CameraStatusOut)
def start_camera(
    camera_id: int,
    service: LiveCameraService = Depends(_service),
    current_user: User = Depends(require_investigator),
):
    return service.start(camera_id, current_user.id)


@router.post("/{camera_id}/stop", response_model=dict)
def stop_camera(
    camera_id: int,
    service: LiveCameraService = Depends(_service),
    current_user: User = Depends(require_investigator),
):
    return service.stop(camera_id, current_user.id)


@router.get("/{camera_id}/status", response_model=CameraStatusOut)
def camera_status(camera_id: int, service: LiveCameraService = Depends(_service)):
    return service.status(camera_id)


@router.get("/{camera_id}/stream")
def stream_camera(
    camera_id: int,
    fps: Optional[int] = Query(None, ge=1, le=30),
    token: Optional[str] = Query(None),
    _: User = Depends(get_current_user),
    service: LiveCameraService = Depends(_service),
):
    """MJPEG live view; auth may ride in ?token= so an <img> can consume it."""
    return service.stream_frames(camera_id, fps)


@router.get("/{camera_id}/snapshot")
def camera_snapshot(
    camera_id: int,
    token: Optional[str] = Query(None),
    _: User = Depends(get_current_user),
    service: LiveCameraService = Depends(_service),
):
    """Single JPEG frame of the current annotated view."""
    return Response(content=service.snapshot(camera_id), media_type="image/jpeg")


@router.get("/{camera_id}/detections", response_model=dict)
def detections(
    camera_id: int,
    limit: int = Query(50, ge=1, le=500),
    service: LiveCameraService = Depends(_service),
):
    return service.detections(camera_id, limit)


@router.get("/{camera_id}/matches", response_model=dict)
def matches(
    camera_id: int,
    limit: int = Query(50, ge=1, le=500),
    service: LiveCameraService = Depends(_service),
):
    return service.matches(camera_id, limit)


@router.get("/{camera_id}/alerts", response_model=AlertListOut)
def camera_alerts(
    camera_id: int,
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    service: LiveCameraService = Depends(_service),
):
    return service.alerts(camera_id, status, page, size)


# ----------------------------------------------------------------------
# Alerts router (cross-camera)
# ----------------------------------------------------------------------
alerts_router = APIRouter(
    prefix="/alerts",
    tags=["Live Camera Alerts"],
    dependencies=[Depends(require_investigator)],
)


@alerts_router.get("", response_model=AlertListOut)
def all_alerts(
    camera_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    service: LiveCameraService = Depends(_service),
):
    return service.alerts(camera_id, status, page, size)


@alerts_router.post("/{alert_id}/review", response_model=AlertOut)
def review_alert(
    alert_id: int,
    payload: AlertReviewIn,
    service: LiveCameraService = Depends(_service),
    current_user: User = Depends(require_investigator),
):
    return service.review_alert(alert_id, payload.decision, current_user.id,
                                payload.note)


# ----------------------------------------------------------------------
# Realtime metadata (WebSocket)
# ----------------------------------------------------------------------
@router.websocket("/ws/live/{camera_id}")
async def live_websocket(websocket: WebSocket, camera_id: int, token: str = ""):
    """Stream live metadata (stats, tracks, matches, alerts) for a camera.

    Authentication rides in the ``?token=`` query parameter (browsers
    cannot attach Authorization headers to WebSocket handshakes).
    """
    if not token or not _valid_ws_token(token):
        await websocket.close(code=4401, reason="Unauthorized")
        return
    await websocket.accept()
    manager = WebSocketManager.get_instance()
    manager.register_loop(camera_id, asyncio.get_running_loop())
    manager.connect(camera_id, websocket)
    try:
        await websocket.send_text(json.dumps({"type": "hello", "camera_id": camera_id}))
        while True:
            message = await websocket.receive_text()
            if message == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        manager.disconnect(camera_id, websocket)
    except Exception as exc:
        logger.warning("live.ws | camera=%d closed: %s", camera_id, exc)
        manager.disconnect(camera_id, websocket)


def _valid_ws_token(token: str) -> bool:
    from backend.utils.security import decode_access_token
    return decode_access_token(token) is not None