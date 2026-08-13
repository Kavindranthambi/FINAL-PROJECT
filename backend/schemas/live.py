"""Pydantic schemas for the Live Camera Monitoring Engine (Sprint 5)."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from backend.models.live_camera import (
    CAMERA_STATUS_DISABLED,
    CAMERA_TYPE_DEMO,
    CAMERA_TYPE_IP,
    CAMERA_TYPE_RTSP,
    CAMERA_TYPE_USB,
)

CAMERA_TYPES = (CAMERA_TYPE_USB, CAMERA_TYPE_IP, CAMERA_TYPE_RTSP, CAMERA_TYPE_DEMO)


# ----------------------------------------------------------------------
# Camera configuration
# ----------------------------------------------------------------------
class CameraCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    type: str = CAMERA_TYPE_USB
    source: str = Field(..., min_length=1, max_length=500)
    username: Optional[str] = None
    password: Optional[str] = None
    location: Optional[str] = Field(None, max_length=255)
    resolution: Optional[str] = Field(None, max_length=50)
    fps: Optional[int] = Field(None, ge=1, le=120)
    enabled: bool = True

    @field_validator("type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        value = value.upper()
        if value not in CAMERA_TYPES:
            raise ValueError(f"type must be one of {', '.join(CAMERA_TYPES)}")
        return value

    @field_validator("resolution")
    @classmethod
    def validate_resolution(cls, value: Optional[str]) -> Optional[str]:
        if value:
            try:
                w, h = value.lower().split("x")
                int(w)
                int(h)
            except ValueError:
                raise ValueError("resolution must be in WIDTHxHEIGHT format")
        return value


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=120)
    type: Optional[str] = None
    source: Optional[str] = Field(None, min_length=1, max_length=500)
    username: Optional[str] = None
    password: Optional[str] = None
    location: Optional[str] = Field(None, max_length=255)
    resolution: Optional[str] = Field(None, max_length=50)
    fps: Optional[int] = Field(None, ge=1, le=120)
    enabled: Optional[bool] = None

    @field_validator("type")
    @classmethod
    def validate_type(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.upper()
        if value not in CAMERA_TYPES:
            raise ValueError(f"type must be one of {', '.join(CAMERA_TYPES)}")
        return value


class CameraOut(BaseModel):
    id: int
    name: str
    type: str
    source: str
    username: Optional[str] = None
    location: Optional[str] = None
    resolution: Optional[str] = None
    fps: Optional[int] = None
    status: str
    enabled: bool
    last_error: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CameraListOut(BaseModel):
    total: int
    items: List[CameraOut]


class UsbDeviceOut(BaseModel):
    index: int
    available: bool
    name: Optional[str] = None


# ----------------------------------------------------------------------
# Diagnostics
# ----------------------------------------------------------------------
class CameraDiagnostics(BaseModel):
    camera_id: int
    camera_available: bool
    stream_opened: bool
    frame_received: bool
    resolution: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    fps: Optional[float] = None
    latency_ms: Optional[float] = None
    frame_drop_rate: Optional[float] = None
    frames_read: int = 0
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    ok: bool


# ----------------------------------------------------------------------
# Runtime status
# ----------------------------------------------------------------------
class CameraStatusOut(BaseModel):
    camera_id: int
    camera_name: str
    status: str
    running: bool
    connected: bool
    session_id: Optional[int] = None
    fps: Optional[float] = None
    target_fps: Optional[int] = None
    latency_ms: Optional[float] = None
    frames_processed: int = 0
    frames_dropped: int = 0
    detection_count: int = 0
    track_count: int = 0
    face_count: int = 0
    match_count: int = 0
    alert_count: int = 0
    connected_since: Optional[datetime] = None
    reconnect_attempts: int = 0
    error: Optional[str] = None


# ----------------------------------------------------------------------
# Detections / matches / alerts
# ----------------------------------------------------------------------
class TrackBoxOut(BaseModel):
    track_id: int
    box: List[float]
    confidence: float
    quality_score: float
    potential_match: bool = False
    match_name: Optional[str] = None
    match_similarity: Optional[float] = None
    confidence_band: Optional[str] = None


class DetectionOut(BaseModel):
    frame_number: int
    timestamp: float
    faces: int
    tracks: List[TrackBoxOut]
    processed_ms: float


class LiveMatchOut(BaseModel):
    id: int
    face_id: int
    matched_person_id: Optional[int] = None
    matched_source: str
    matched_name: Optional[str] = None
    similarity_score: float
    distance: float
    confidence_band: str
    created_at: datetime
    camera_id: Optional[int] = None
    track_id: Optional[int] = None
    snapshot_url: Optional[str] = None
    quality_score: Optional[float] = None


class AlertOut(BaseModel):
    id: int
    camera_id: int
    track_id: int
    matched_person_id: Optional[int] = None
    matched_source: str
    matched_name: Optional[str] = None
    similarity_score: float
    confidence_band: str
    observation_count: int
    snapshot_url: Optional[str] = None
    status: str
    created_at: datetime
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    review_note: Optional[str] = None


class AlertListOut(BaseModel):
    total: int
    items: List[AlertOut]


class AlertReviewIn(BaseModel):
    decision: str = Field(..., pattern="^(CONFIRMED|REJECTED)$")
    note: Optional[str] = Field(None, max_length=500)


# ----------------------------------------------------------------------
# Websocket payloads
# ----------------------------------------------------------------------
class WsCameraStatus(BaseModel):
    type: str = "camera_status"
    camera_id: int
    status: str
    reconnect_attempts: int = 0


class WsFrameStats(BaseModel):
    type: str = "frame_stats"
    camera_id: int
    session_id: Optional[int] = None
    fps: float
    latency_ms: float
    frames_processed: int
    frames_dropped: int
    faces: int
    tracks: List[TrackBoxOut]


class WsMatch(BaseModel):
    type: str = "match"
    camera_id: int
    track_id: int
    matched_person_id: Optional[int] = None
    matched_source: str
    matched_name: Optional[str] = None
    similarity_score: float
    confidence_band: str
    timestamp: float
    observation_count: int


class WsAlert(BaseModel):
    type: str = "alert"
    camera_id: int
    alert: AlertOut
