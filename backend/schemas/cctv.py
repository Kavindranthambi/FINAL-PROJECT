"""Pydantic schemas for the Historical CCTV Analytics API (Sprint 4)."""
from __future__ import annotations

import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# ------------------------------------------------------------------
# Videos
# ------------------------------------------------------------------
class VideoOut(BaseModel):
    id: int
    camera_id: Optional[str] = None
    filename: str
    original_name: Optional[str] = None
    file_size: int
    sha256: Optional[str] = None
    duration: Optional[float] = None
    fps: Optional[float] = None
    resolution: Optional[dict] = None
    codec: Optional[str] = None
    container: Optional[str] = None
    processing_status: str
    processing_progress: float
    error_message: Optional[str] = None
    frame_count: int = 0
    person_count: int = 0
    face_count: int = 0
    embedding_count: int = 0
    created_at: Optional[datetime.datetime] = None
    processed_at: Optional[datetime.datetime] = None


class VideoListOut(BaseModel):
    page: int
    size: int
    total: int
    items: List[VideoOut]


class VideoStatusOut(BaseModel):
    video_id: int
    processing_status: str
    processing_progress: float
    error_message: Optional[str] = None
    live: dict = Field(default_factory=dict)


class FrameOut(BaseModel):
    id: int
    video_id: int
    frame_number: int
    timestamp: float
    scene_change: bool
    motion_score: float
    saved_path: Optional[str] = None
    image_url: Optional[str] = None


class TrackOut(BaseModel):
    id: int
    video_id: int
    track_id: int
    entry_timestamp: float
    exit_timestamp: Optional[float] = None
    duration: Optional[float] = None
    first_seen: int
    last_seen: int
    frames_count: int
    best_face_id: Optional[int] = None
    movement: List[dict] = Field(default_factory=list)


class HistoricalFaceOut(BaseModel):
    id: int
    track_id: int
    frame_number: int
    timestamp: float
    quality_score: float
    confidence: float
    image_path: str
    image_url: Optional[str] = None
    box: Optional[List[float]] = None
    is_best: bool
    embedding_id: Optional[int] = None
    embedding_model: Optional[str] = None


# ------------------------------------------------------------------
# Search
# ------------------------------------------------------------------
class FaceSearchHitOut(BaseModel):
    face_id: int
    track_pk_id: Optional[int] = None
    track_id: Optional[int] = None
    video_id: Optional[int] = None
    video_filename: Optional[str] = None
    camera_id: Optional[str] = None
    timestamp: Optional[float] = None
    frame_number: Optional[int] = None
    quality_score: Optional[float] = None
    image_path: Optional[str] = None
    score: Optional[float] = None


class SimilaritySearchRequest(BaseModel):
    top_k: int = Field(10, ge=1, le=200)
    threshold: Optional[float] = Field(None, ge=0.0, le=1.0)
    video_id: Optional[int] = None
    camera_id: Optional[str] = None


class AnalyticsOut(BaseModel):
    total_videos: int
    processed_videos: int
    total_persons: int
    total_faces: int
    total_embeddings: int
    total_frames: int
    average_processing_seconds: float
    storage_bytes: int