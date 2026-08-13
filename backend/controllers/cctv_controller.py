"""
CCTV Controller - HTTP layer over CCTVService (Historical CCTV Analytics
Engine, Sprint 4).

Auth: every route is protected by the shared auth middleware
(``backend/middleware/auth_middleware.py``); video upload additionally
requires the ``upload_video`` permission.

All AI work is offloaded: upload returns immediately, processing runs in
the background (local thread or Celery), and polling status endpoints
report progress.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.database.session import get_db
from backend.middleware.auth_middleware import require_investigator
from backend.schemas.cctv import (
    AnalyticsOut,
    VideoListOut,
    VideoOut,
    VideoStatusOut,
)
from backend.services.cctv_service import CCTVService

router = APIRouter(
    prefix="/cctv",
    tags=["CCTV Historical Analytics"],
    dependencies=[Depends(require_investigator)],
)


def _service(db: Session = Depends(get_db)) -> CCTVService:
    return CCTVService(db)


# ------------------------------------------------------------------
# Upload & management
# ------------------------------------------------------------------
@router.post("/videos", response_model=dict, status_code=201)
def upload_video(
    file: UploadFile = File(...),
    camera_id: Optional[str] = Form(None),
    auto_start: bool = Form(True),
    service: CCTVService = Depends(_service),
):
    """Upload a CCTV recording; processing starts automatically by default."""
    return service.upload(file, camera_id=camera_id, auto_start=auto_start)


@router.post("/videos/batch", response_model=dict)
def upload_videos_batch(
    files: List[UploadFile] = File(...),
    camera_id: Optional[str] = Form(None),
    auto_start: bool = Form(True),
    service: CCTVService = Depends(_service),
):
    """Upload many recordings at once; each file is validated separately."""
    return service.upload_batch(files, camera_id=camera_id, auto_start=auto_start)


# ------------------------------------------------------------------
# Resumable chunked upload (large files, progress, cancel)
# ------------------------------------------------------------------
@router.post("/upload/init", response_model=dict)
def init_chunk_upload(
    filename: str = Form(...),
    total_size: int = Form(...),
    camera_id: Optional[str] = Form(None),
    auto_start: bool = Form(True),
    service: CCTVService = Depends(_service),
):
    """Open a chunked upload session for a large recording."""
    return service.init_chunk_upload(
        filename, total_size, camera_id=camera_id, auto_start=auto_start
    )


@router.post("/upload/{upload_id}/chunk", response_model=dict)
def upload_chunk(
    upload_id: str,
    index: int = Form(...),
    chunk: UploadFile = File(...),
    service: CCTVService = Depends(_service),
):
    """Persist one chunk (binary body) and return cumulative progress."""
    data = chunk.file.read()
    chunk.file.close()
    return service.upload_chunk(upload_id, index, data)


@router.post("/upload/{upload_id}/complete", response_model=dict)
def complete_chunk_upload(
    upload_id: str,
    camera_id: Optional[str] = Form(None),
    auto_start: bool = Form(True),
    service: CCTVService = Depends(_service),
):
    """Finalize a chunked upload: dedupe, validate, persist, auto-process."""
    return service.complete_chunk_upload(
        upload_id, camera_id=camera_id, auto_start=auto_start
    )


@router.post("/upload/{upload_id}/cancel", response_model=dict)
def cancel_chunk_upload(upload_id: str, service: CCTVService = Depends(_service)):
    """Abort a chunked upload and free its partial file."""
    return service.cancel_chunk_upload(upload_id)


@router.get("/videos", response_model=VideoListOut)
def list_videos(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    camera_id: Optional[str] = Query(None),
    service: CCTVService = Depends(_service),
):
    return service.list_videos(page, size, status, camera_id)


@router.get("/videos/{video_id}", response_model=VideoOut)
def get_video(video_id: int, service: CCTVService = Depends(_service)):
    return service.get_video(video_id)


@router.get("/videos/{video_id}/file")
def stream_video(video_id: int, service: CCTVService = Depends(_service)):
    """Stream the original recording (range requests supported)."""
    return service.video_file_response(video_id)


@router.delete("/videos/{video_id}", response_model=dict)
def delete_video(video_id: int, service: CCTVService = Depends(_service)):
    return service.delete_video(video_id)


# ------------------------------------------------------------------
# Processing lifecycle
# ------------------------------------------------------------------
@router.post("/videos/{video_id}/process", response_model=dict)
def start_processing(video_id: int, service: CCTVService = Depends(_service)):
    return service.start_processing(video_id)


@router.get("/videos/{video_id}/status", response_model=VideoStatusOut)
def video_status(video_id: int, service: CCTVService = Depends(_service)):
    return service.status(video_id)


@router.post("/videos/{video_id}/pause", response_model=dict)
def pause_video(video_id: int, service: CCTVService = Depends(_service)):
    return service.pause(video_id)


@router.post("/videos/{video_id}/resume", response_model=dict)
def resume_video(video_id: int, service: CCTVService = Depends(_service)):
    return service.resume(video_id)


@router.post("/videos/{video_id}/cancel", response_model=dict)
def cancel_video(video_id: int, service: CCTVService = Depends(_service)):
    return service.cancel(video_id)


# ------------------------------------------------------------------
# Retrieval
# ------------------------------------------------------------------
@router.get("/videos/{video_id}/frames", response_model=dict)
def list_frames(
    video_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=500),
    service: CCTVService = Depends(_service),
):
    return service.list_frames(video_id, page, size)


@router.get("/videos/{video_id}/tracks", response_model=dict)
def list_tracks(video_id: int, service: CCTVService = Depends(_service)):
    return service.list_tracks(video_id)


@router.get("/videos/{video_id}/faces", response_model=dict)
def list_faces(
    video_id: int,
    track_id: Optional[int] = Query(None),
    service: CCTVService = Depends(_service),
):
    return service.list_faces(video_id, track_id)


# ------------------------------------------------------------------
# Search
# ------------------------------------------------------------------
@router.get("/search/faces", response_model=dict)
def search_faces(
    video_id: Optional[int] = Query(None),
    camera_id: Optional[str] = Query(None),
    track_id: Optional[int] = Query(None),
    timestamp_from: Optional[float] = Query(None),
    timestamp_to: Optional[float] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    min_quality: Optional[float] = Query(None, ge=0, le=100),
    page: int = Query(1, ge=1),
    size: int = Query(100, ge=1, le=500),
    service: CCTVService = Depends(_service),
):
    """Metadata-only face search (filters on video/date/quality)."""
    return service.search_faces(
        {
            "video_id": video_id,
            "camera_id": camera_id,
            "track_id": track_id,
            "timestamp_from": timestamp_from,
            "timestamp_to": timestamp_to,
            "date_from": date_from,
            "date_to": date_to,
            "min_quality": min_quality,
        },
        page,
        size,
    )


@router.post("/search/similar", response_model=dict)
def search_similar(
    file: Optional[UploadFile] = File(None),
    embedding: Optional[str] = Form(None),
    top_k: int = Form(10, ge=1, le=200),
    threshold: Optional[float] = Form(None, ge=0.0, le=1.0),
    video_id: Optional[int] = Form(None),
    camera_id: Optional[str] = Form(None),
    service: CCTVService = Depends(_service),
):
    """Face-similarity search over historical snapshots (image or vector).

    Either upload a face photo (`file`) or pass a JSON embedding array
    (`embedding="[0.1, 0.2, ...]"`, 512 floats).
    """
    return service.search_similar(
        embedding_raw=embedding,
        file=file,
        top_k=top_k,
        threshold=threshold,
        video_id=video_id,
        camera_id=camera_id,
    )


# ------------------------------------------------------------------
# Analytics
# ------------------------------------------------------------------
@router.get("/analytics", response_model=AnalyticsOut)
def analytics(service: CCTVService = Depends(_service)):
    return service.analytics()