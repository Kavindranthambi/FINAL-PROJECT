"""
CCTVService - application-layer facade for the Historical CCTV Engine.

Responsibilities
----------------
* upload & validate video files           (extension / size / dedup by sha256)
* persist + probe metadata                (ffprobe/OpenCV on the file)
* async processing orchestration          (VideoTaskManager: local/celery)
* status / pause / resume / cancel        (DB row is source of truth)
* retrieval of frames / tracks / faces    (repository)
* historical similarity + metadata search (face_search service)
* analytics summary                       (repository)

The AI engine itself (probe / sampler / tracker / pipeline) lives under
``backend.ai.cctv_engine``; this service never manipulates numpy frames.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from typing import List, Optional, Tuple

from fastapi import UploadFile
from sqlalchemy.orm import Session

from backend.ai.cctv_engine.face_search.face_search_service import (
    HistoricalFaceSearch,
    FaceSearchHit,
)
from backend.ai.cctv_engine.probe.video_probe import probe_video
from backend.ai.cctv_engine.tasks.video_task_manager import VideoTaskManager
from backend.ai.cctv_engine.utils.video_utils import (
    extension_allowed,
    unique_upload_path,
)
from backend.config.config import settings
from backend.repositories.base import BaseRepository
from backend.repositories.cctv_repository import CCTVRepository
from backend.utils.exceptions import (
    DomainException,
    FileTooLargeError,
    InvalidFileTypeError,
    VideoAlreadyExistsError,
    NotFoundError,
)
from backend.utils.logger import logger


_VIDEO_MIME = {
    "mp4": "video/mp4",
    "avi": "video/x-msvideo",
    "mov": "video/quicktime",
    "mkv": "video/x-matroska",
}


class CCTVService:
    """API-facing coordinator of all CCTV endpoints."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = CCTVRepository(db)
        self.tasks = VideoTaskManager.get_instance()

    # ==================================================================
    # Upload
    # ==================================================================
    def upload(
        self,
        file: UploadFile,
        camera_id: Optional[str] = None,
        auto_start: bool = True,
    ) -> dict:
        """Validate, dedupe, persist and (optionally) kick off processing."""
        if not file or not file.filename:
            raise InvalidFileTypeError("No file provided")
        if not extension_allowed(file.filename):
            raise InvalidFileTypeError(
                f"Unsupported file format. Allowed: {settings.CCTV_ALLOWED_EXTENSIONS}"
            )

        # read in chunks for max-upload enforcement + sha256 dedup
        sha = hashlib.sha256()
        size = 0
        chunk_size = 4 * 1024 * 1024
        buffer_path = None
        try:
            import tempfile
            fd, buffer_path = tempfile.mkstemp(suffix=".upload")
            with os.fdopen(fd, "wb") as out:
                while True:
                    chunk = file.file.read(chunk_size)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > settings.CCTV_MAX_VIDEO_BYTES:
                        raise FileTooLargeError(
                            f"Video exceeds the {settings.CCTV_MAX_VIDEO_BYTES // (1024 * 1024)} MB upload limit"
                        )
                    sha.update(chunk)
                    out.write(chunk)
        finally:
            file.file.close()

        return self._finalize_upload(
            buffer_path, size, sha.hexdigest(), file.filename,
            camera_id=camera_id, auto_start=auto_start,
        )

    def _finalize_upload(
        self,
        buffer_path: str,
        size: int,
        digest: str,
        original_name: str,
        camera_id: Optional[str] = None,
        auto_start: bool = True,
    ) -> dict:
        """Common tail of every upload path: dedupe, probe, validate, persist,
        and (optionally) launch background processing. The caller is
        responsible for the temporary file lifecycle on failure."""
        existing = self.repo.get_video_by_sha256(digest)
        if existing:
            if buffer_path and os.path.exists(buffer_path):
                os.remove(buffer_path)
            raise VideoAlreadyExistsError(
                f"A video with the same content already exists (video id {existing.id})",
                video_id=existing.id,
            )

        target = unique_upload_path(original_name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.abspath(buffer_path) != os.path.abspath(target):
            shutil.move(buffer_path, target)

        try:
            metadata = probe_video(target, size)
            if not metadata.is_readable():
                os.remove(target)
                raise InvalidFileTypeError("Uploaded file could not be decoded as video")
            self._validate_metadata(metadata)
        except Exception:
            if os.path.exists(target):
                os.remove(target)
            raise

        record = self.repo.create_video(
            filename=os.path.basename(target),
            original_name=original_name,
            file_path=target,
            file_size=size,
            sha256=digest,
            camera_id=camera_id,
        )
        self.repo.set_video_probe(record.id, metadata.to_dict())

        if auto_start:
            self.start_processing(record.id)

        logger.info(
            "cctv.upload | id=%d | file=%s | size=%d | codec=%s | duration=%.2fs",
            record.id, original_name, size, metadata.codec, metadata.duration,
        )
        return {"video_id": record.id, "message": "Video uploaded successfully"}

    # ==================================================================
    # Resumable chunked upload (Module 1: large files)
    # ==================================================================
    def init_chunk_upload(
        self,
        filename: Optional[str],
        total_size: Optional[int],
        camera_id: Optional[str] = None,
        auto_start: bool = True,
    ) -> dict:
        """Create a chunked-upload session; returns upload_id + chunk plan."""
        if not filename:
            raise InvalidFileTypeError("No file name provided")
        from backend.ai.cctv_engine.upload.chunk_upload_manager import (
            ChunkUploadManager,
        )
        plan = ChunkUploadManager.get_instance().init(
            filename=filename, total_size=int(total_size or 0)
        )
        plan["camera_id"] = camera_id
        plan["auto_start"] = bool(auto_start)
        return plan

    def upload_chunk(self, upload_id: str, index: int, chunk: bytes) -> dict:
        """Persist one chunk of a resumable upload; returns current progress."""
        if not chunk:
            from backend.utils.exceptions import ValidationError
            raise ValidationError("Empty chunk body")
        from backend.ai.cctv_engine.upload.chunk_upload_manager import (
            ChunkUploadManager,
        )
        return ChunkUploadManager.get_instance().upload_chunk(upload_id, index, chunk)

    def complete_chunk_upload(
        self,
        upload_id: str,
        camera_id: Optional[str] = None,
        auto_start: bool = True,
    ) -> dict:
        """Finish a chunked upload: dedupe, probe, persist, auto-process."""
        from backend.ai.cctv_engine.upload.chunk_upload_manager import (
            ChunkUploadManager,
        )
        manager = ChunkUploadManager.get_instance()
        session = manager.complete(upload_id)
        return self._finalize_upload(
            session["part_path"],
            session["file_size"],
            session["sha256"],
            session["filename"],
            camera_id=camera_id,
            auto_start=auto_start,
        )

    def cancel_chunk_upload(self, upload_id: str) -> dict:
        """Abort a resumable upload and free its partial file."""
        from backend.ai.cctv_engine.upload.chunk_upload_manager import (
            ChunkUploadManager,
        )
        cancelled = ChunkUploadManager.get_instance().cancel(upload_id)
        return {
            "upload_id": upload_id,
            "cancelled": cancelled,
            "message": "Upload cancelled" if cancelled else "Upload session not found",
        }

    def upload_batch(
        self,
        files: List[UploadFile],
        camera_id: Optional[str] = None,
        auto_start: bool = True,
    ) -> dict:
        """Upload many files; each is validated independently."""
        if not files:
            raise InvalidFileTypeError("No files provided")
        results = []
        for file in files:
            try:
                result = self.upload(file, camera_id=camera_id, auto_start=auto_start)
                results.append({
                    "filename": file.filename,
                    "success": True,
                    "video_id": result["video_id"],
                })
            except DomainException as exc:
                results.append({
                    "filename": file.filename,
                    "success": False,
                    "error": exc.message,
                })
        succeeded = sum(1 for r in results if r["success"])
        return {
            "total": len(results),
            "succeeded": succeeded,
            "failed": len(results) - succeeded,
            "items": results,
        }

    @staticmethod
    def _validate_metadata(metadata) -> None:
        if metadata.duration < settings.CCTV_MIN_DURATION_SECONDS:
            raise InvalidFileTypeError(
                f"Video is too short; minimum {settings.CCTV_MIN_DURATION_SECONDS}s required"
            )
        if metadata.duration > settings.CCTV_MAX_DURATION_SECONDS:
            raise InvalidFileTypeError(
                f"Video is too long; maximum {settings.CCTV_MAX_DURATION_SECONDS}s allowed"
            )
        shortest_edge = min(metadata.width, metadata.height)
        if shortest_edge < settings.CCTV_MIN_VIDEO_RESOLUTION:
            raise InvalidFileTypeError(
                f"Video resolution too low; minimum shortest edge is "
                f"{settings.CCTV_MIN_VIDEO_RESOLUTION}px (got {shortest_edge}px)"
            )

    # ==================================================================
    # Processing orchestration
    # ==================================================================
    def start_processing(self, video_id: int) -> dict:
        video = self.repo.get_video(video_id)
        if not video:
            raise NotFoundError(f"Video {video_id} not found")
        live = self.tasks.status(video_id)
        if live and live.get("running"):
            raise DomainException(f"Video {video_id} is already processing")
        if video.processing_status in ("processing", "queued") and live is not None:
            raise DomainException(
                f"Video {video_id} is already {video.processing_status}"
            )
        self.repo.update_processing(video_id, "queued", progress=0.0)
        self.tasks.start(video_id)
        return {
            "video_id": video_id,
            "status": "queued",
            "message": "Processing started",
        }

    def status(self, video_id: int) -> dict:
        video = self.repo.get_video(video_id)
        if not video:
            raise NotFoundError(f"Video {video_id} not found")
        live = self.tasks.status(video_id)
        return {
            "video_id": video.id,
            "processing_status": video.processing_status,
            "processing_progress": video.processing_progress,
            "error_message": video.error_message,
            "live": live or {},
        }

    def pause(self, video_id: int) -> dict:
        self.tasks.pause(video_id)
        return {"video_id": video_id, "status": "pause_requested"}

    def resume(self, video_id: int) -> dict:
        self.tasks.resume(video_id)
        return {"video_id": video_id, "status": "resume_requested"}

    def cancel(self, video_id: int) -> dict:
        self.tasks.cancel(video_id)
        return {"video_id": video_id, "status": "cancel_requested"}

    # ==================================================================
    # Retrieval
    # ==================================================================
    def video_file_response(self, video_id: int) -> "FileResponse":
        """Serve the original recording for in-browser playback (range-aware)."""
        from fastapi.responses import FileResponse

        record = self.repo.get_video(video_id)
        if not record:
            raise NotFoundError(f"Video {video_id} not found")
        if not record.file_path or not os.path.exists(record.file_path):
            raise NotFoundError(f"Recording file for video {video_id} is missing on disk")
        media_type = _VIDEO_MIME.get(
            os.path.splitext(record.file_path)[1].lstrip(".").lower(), "video/mp4"
        )
        return FileResponse(
            record.file_path,
            media_type=media_type,
            filename=record.original_name or record.filename,
            content_disposition_type="inline",
        )

    def list_videos(self, page: int, size: int, status: Optional[str],
                    camera_id: Optional[str]) -> dict:
        rows = self.repo.list_videos(page, size, status=status, camera_id=camera_id)
        total = self.repo.count_videos(status=status)
        return {
            "page": page,
            "size": size,
            "total": total,
            "items": [self._video_payload(r) for r in rows],
        }

    def get_video(self, video_id: int) -> dict:
        record = self.repo.get_video(video_id)
        if not record:
            raise NotFoundError(f"Video {video_id} not found")
        return self._video_payload(record, include_paths=True)

    def delete_video(self, video_id: int) -> dict:
        record = self.repo.get_video(video_id)
        if not record:
            raise NotFoundError(f"Video {video_id} not found")
        self.tasks.cancel(video_id)
        file_path = record.file_path
        self.repo.delete_video(video_id)
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError as exc:
                logger.warning("cctv.delete | failed to remove %s: %s", file_path, exc)
        # clean derived artifacts
        for sub in ("frames", "faces"):
            d = os.path.abspath(os.path.join(settings.CCTV_OUTPUT_DIR, sub, f"video_{video_id}"))
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
        return {"video_id": video_id, "message": "Video deleted"}

    def list_frames(self, video_id: int, page: int, size: int) -> dict:
        record = self.repo.get_video(video_id)
        if not record:
            raise NotFoundError(f"Video {video_id} not found")
        rows = self.repo.list_frames(video_id, limit=size, offset=(page - 1) * size)
        return {
            "video_id": video_id,
            "page": page,
            "size": size,
            "total": self.repo.count_frames(video_id),
            "items": [self._frame_payload(r) for r in rows],
        }

    def list_tracks(self, video_id: int) -> dict:
        record = self.repo.get_video(video_id)
        if not record:
            raise NotFoundError(f"Video {video_id} not found")
        rows = self.repo.list_tracks(video_id)
        return {
            "video_id": video_id,
            "total": len(rows),
            "items": [self._track_payload(r) for r in rows],
        }

    def list_faces(self, video_id: int, track_pk_id: Optional[int]) -> dict:
        rows = self.repo.list_faces(track_pk_id=track_pk_id, video_id=video_id)
        return {
            "video_id": video_id,
            "total": len(rows),
            "items": [self._face_payload(r) for r in rows],
        }

    # ==================================================================
    # Search
    # ==================================================================
    def search_faces(self, filters: dict, page: int, size: int) -> dict:
        searcher = HistoricalFaceSearch(self.db)
        hits = searcher.search_by_metadata(
            video_id=filters.get("video_id"),
            camera_id=filters.get("camera_id"),
            track_id=filters.get("track_id"),
            timestamp_from=filters.get("timestamp_from"),
            timestamp_to=filters.get("timestamp_to"),
            date_from=filters.get("date_from"),
            date_to=filters.get("date_to"),
            min_quality=filters.get("min_quality"),
            limit=size,
        )
        total = len(hits)
        return {"page": page, "size": size, "total": total, "items": hits}

    def search_similar(
        self,
        embedding_raw: Optional[str],
        file: Optional[UploadFile],
        top_k: int,
        threshold: Optional[float],
        video_id: Optional[int],
        camera_id: Optional[str],
    ) -> dict:
        query_vec = self._parse_embedding(embedding_raw)
        if query_vec is None and file is not None:
            query_vec = self._embed_upload(file)
        if query_vec is None:
            from backend.utils.exceptions import ValidationError
            raise ValidationError("Provide either an embedding (JSON) or an image file")

        searcher = HistoricalFaceSearch(self.db)
        hits: List[FaceSearchHit] = searcher.search_by_embedding(
            query_vec,
            top_k=top_k,
            threshold=threshold,
            video_id=video_id,
            camera_id=camera_id,
        )
        return {
            "query_type": "image" if file else "embedding",
            "top_k": top_k,
            "threshold": threshold,
            "hits": [h.to_dict() for h in hits],
        }

    @staticmethod
    def _parse_embedding(raw: Optional[str]) -> Optional[List[float]]:
        if not raw:
            return None
        import json
        try:
            values = json.loads(raw)
        except (ValueError, TypeError):
            values = [v.strip() for v in raw.split(",") if v.strip()]
        if not isinstance(values, list):
            values = []
        try:
            vector = [float(v) for v in values]
        except (TypeError, ValueError):
            from backend.utils.exceptions import ValidationError
            raise ValidationError("embedding must be a JSON array of floats")
        if not vector:
            return None
        return vector

    def _embed_upload(self, file: UploadFile) -> List[float]:
        from backend.ai.face_engine.services.face_service import FaceService
        from backend.validators.image_validator import validate_upload_file
        validate_upload_file(file)
        data = file.file.read()
        service = FaceService()
        image = service.decode_image(data, content_type=file.content_type)
        detection = service.detect_single_face(image, enforce_single=True)
        aligned = service.align_face(image, detection)
        embedding = service.generate_embedding(aligned.image)
        return embedding.vector_list

    # ==================================================================
    # Analytics
    # ==================================================================
    def analytics(self) -> dict:
        return self.repo.analytics()

    # ==================================================================
    # Payload builders
    # ==================================================================
    @staticmethod
    def _video_payload(record, include_paths: bool = False) -> dict:
        payload = record.to_dict()
        if include_paths:
            payload["file_path"] = record.file_path
        return payload

    @staticmethod
    def _frame_payload(frame) -> dict:
        payload = frame.to_dict()
        if frame.saved_path:
            payload["image_url"] = CCTVService.static_url(frame.saved_path)
        return payload

    @staticmethod
    def _track_payload(track) -> dict:
        payload = track.to_dict()
        payload["movement"] = track.movement_list
        return payload

    @staticmethod
    def _face_payload(face) -> dict:
        payload = face.to_dict()
        payload["image_url"] = CCTVService.static_url(face.image_path)
        return payload

    @staticmethod
    def static_url(abs_path: str) -> Optional[str]:
        """Convert an absolute frame/face path into a web-served URL."""
        from backend.ai.cctv_engine.utils.urls import static_url as _static_url
        return _static_url(abs_path)