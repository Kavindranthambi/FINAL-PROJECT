"""
CCTVRepository - persistence layer for the Historical CCTV Analytics Engine.

CRUD over the five historical tables:
videos, frames, tracked_persons, historical_faces, historical_embeddings.

Future modules (Live Camera, Witness AI, Evidence Fusion) query the
same repository to access this historical database.
"""
from __future__ import annotations

import datetime
import json
from typing import List, Optional

import numpy as np
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload

from backend.ai.face_engine.models.schemas import FaceEmbedding
from backend.models.cctv import (
    FrameRecord,
    HistoricalEmbeddingRecord,
    HistoricalFaceRecord,
    TrackedPersonRecord,
    VideoRecord,
)
from backend.repositories.base import BaseRepository


def _processing_time_expression(is_postgres: bool = False):
    """SQL expression for (processed_at - created_at) in days.

    SQLite has no interval type, so its native ``julianday`` diff is used;
    on PostgreSQL the epoch of the interval is extracted instead. The
    result is always measured in *days* for a uniform caller contract.
    """
    if is_postgres:
        delta = VideoRecord.processed_at - VideoRecord.created_at
        return func.extract("epoch", delta) / 86400.0
    return (
        func.julianday(VideoRecord.processed_at)
        - func.julianday(VideoRecord.created_at)
    )


class CCTVRepository(BaseRepository[VideoRecord]):
    """Historical CCTV persistence + search queries."""

    def __init__(self, db: Session):
        super().__init__(VideoRecord, db)

    # ------------------------------------------------------------------
    # Videos
    # ------------------------------------------------------------------
    def create_video(
        self,
        filename: str,
        file_path: str,
        original_name: Optional[str] = None,
        file_size: int = 0,
        sha256: Optional[str] = None,
        camera_id: Optional[str] = None,
        uploaded_by: Optional[int] = None,
    ) -> VideoRecord:
        record = VideoRecord(
            filename=filename,
            original_name=original_name,
            file_path=file_path,
            file_size=file_size,
            sha256=sha256,
            camera_id=camera_id,
            uploaded_by=uploaded_by,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get_video(self, video_id: int) -> Optional[VideoRecord]:
        return self.db.get(VideoRecord, video_id)

    def get_video_by_sha256(self, sha256: str) -> Optional[VideoRecord]:
        return (
            self.db.query(VideoRecord)
            .filter(VideoRecord.sha256 == sha256)
            .first()
        )

    def list_videos(
        self,
        page: int = 1,
        size: int = 20,
        status: Optional[str] = None,
        camera_id: Optional[str] = None,
    ) -> List[VideoRecord]:
        query = self.db.query(VideoRecord)
        if status:
            query = query.filter(VideoRecord.processing_status == status)
        if camera_id:
            query = query.filter(VideoRecord.camera_id == camera_id)
        return (
            query.order_by(VideoRecord.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
            .all()
        )

    def count_videos(self, status: Optional[str] = None) -> int:
        query = self.db.query(VideoRecord)
        if status:
            query = query.filter(VideoRecord.processing_status == status)
        return query.count()

    def set_video_probe(self, video_id: int, info: dict) -> Optional[VideoRecord]:
        record = self.get_video(video_id)
        if not record:
            return None
        allowed = {"duration", "fps", "width", "height", "codec", "container"}
        for key, value in info.items():
            if key in allowed and value is not None:
                setattr(record, key, value)
        self.db.commit()
        self.db.refresh(record)
        return record

    def reset_stale_processing(self) -> int:
        """Mark queued/processing rows as failed after an unclean shutdown."""
        stale = (
            self.db.query(VideoRecord)
            .filter(VideoRecord.processing_status.in_(["queued", "processing"]))
            .all()
        )
        for record in stale:
            record.processing_status = "failed"
            record.error_message = "Processing interrupted by server restart"
        if stale:
            self.db.commit()
        return len(stale)

    def update_processing(
        self, video_id: int, status: str,
        progress: Optional[float] = None,
        error: Optional[str] = None,
    ) -> Optional[VideoRecord]:
        record = self.get_video(video_id)
        if not record:
            return None
        record.processing_status = status
        if progress is not None:
            record.processing_progress = float(progress)
        if error is not None:
            record.error_message = error
        elif status not in ("failed",):
            record.error_message = None
        if status == "completed":
            record.processed_at = datetime.datetime.utcnow()
        self.db.commit()
        self.db.refresh(record)
        return record

    def update_counts(
        self, video_id: int,
        frame_count: int = 0,
        person_count: int = 0,
        face_count: int = 0,
        embedding_count: int = 0,
    ) -> None:
        record = self.get_video(video_id)
        if not record:
            return
        if frame_count:
            record.frame_count = frame_count
        if person_count:
            record.person_count = person_count
        if face_count:
            record.face_count = face_count
        if embedding_count:
            record.embedding_count = embedding_count
        self.db.commit()

    def delete_video(self, video_id: int) -> bool:
        record = self.get_video(video_id)
        if not record:
            return False
        self.db.delete(record)
        self.db.commit()
        return True

    def delete_analysis(self, video_id: int) -> None:
        """Remove every derived row (embeddings, faces, tracks, frames) for a
        video so a re-run starts from a clean slate."""
        from backend.models.cctv import (
            FrameRecord,
            HistoricalEmbeddingRecord,
            HistoricalFaceRecord,
            TrackedPersonRecord,
        )

        track_ids = self.db.query(TrackedPersonRecord.id).filter_by(video_id=video_id)
        face_ids = self.db.query(HistoricalFaceRecord.id).filter(
            HistoricalFaceRecord.track_id.in_(track_ids)
        )
        self.db.query(HistoricalEmbeddingRecord).filter(
            HistoricalEmbeddingRecord.face_id.in_(face_ids)
        ).delete(synchronize_session=False)
        self.db.query(HistoricalFaceRecord).filter(
            HistoricalFaceRecord.track_id.in_(track_ids)
        ).delete(synchronize_session=False)
        self.db.query(TrackedPersonRecord).filter_by(video_id=video_id).delete(
            synchronize_session=False
        )
        self.db.query(FrameRecord).filter_by(video_id=video_id).delete(
            synchronize_session=False
        )
        self.db.commit()

    # ------------------------------------------------------------------
    # Frames
    # ------------------------------------------------------------------
    def create_frame(self, video_id: int, frame_number: int, timestamp: float,
                     scene_change: bool = False, motion_score: float = 0.0,
                     saved_path: Optional[str] = None) -> FrameRecord:
        record = FrameRecord(
            video_id=video_id,
            frame_number=int(frame_number),
            timestamp=float(timestamp),
            scene_change=bool(scene_change),
            motion_score=float(motion_score),
            saved_path=saved_path,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def list_frames(self, video_id: int, limit: int = 1000, offset: int = 0) -> List[FrameRecord]:
        return (
            self.db.query(FrameRecord)
            .filter(FrameRecord.video_id == video_id)
            .order_by(FrameRecord.frame_number.asc())
            .offset(offset).limit(limit)
            .all()
        )

    def count_frames(self, video_id: Optional[int] = None) -> int:
        query = self.db.query(FrameRecord)
        if video_id is not None:
            query = query.filter(FrameRecord.video_id == video_id)
        return query.count()

    def get_frame(self, frame_id: int) -> Optional[FrameRecord]:
        return self.db.get(FrameRecord, frame_id)

    def clear_frames(self, video_id: int) -> None:
        self.db.query(FrameRecord).filter(FrameRecord.video_id == video_id).delete()
        self.db.commit()

    # ------------------------------------------------------------------
    # Tracked persons
    # ------------------------------------------------------------------
    def create_track(
        self,
        video_id: int,
        track_id: int,
        entry_timestamp: float,
        exit_timestamp: float,
        first_seen: int,
        last_seen: int,
        frames_count: int,
        movement: List[dict],
    ) -> TrackedPersonRecord:
        record = TrackedPersonRecord(
            video_id=video_id,
            track_id=int(track_id),
            entry_timestamp=float(entry_timestamp),
            exit_timestamp=float(exit_timestamp),
            first_seen=int(first_seen),
            last_seen=int(last_seen),
            frames_count=int(frames_count),
        )
        record.movement_list = movement
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def list_tracks(self, video_id: int) -> List[TrackedPersonRecord]:
        return (
            self.db.query(TrackedPersonRecord)
            .filter(TrackedPersonRecord.video_id == video_id)
            .order_by(TrackedPersonRecord.track_id.asc())
            .all()
        )

    def get_track(self, track_pk_id: int) -> Optional[TrackedPersonRecord]:
        return self.db.get(TrackedPersonRecord, track_pk_id)

    def get_track_by_video_track(self, video_id: int, track_id: int) -> Optional[TrackedPersonRecord]:
        return (
            self.db.query(TrackedPersonRecord)
            .filter(
                TrackedPersonRecord.video_id == video_id,
                TrackedPersonRecord.track_id == track_id,
            )
            .first()
        )

    def set_track_best_face(self, track_pk_id: int, face_id: int) -> None:
        record = self.get_track(track_pk_id)
        if record:
            record.best_face_id = face_id
            self.db.commit()

    def count_tracks(self, video_id: Optional[int] = None) -> int:
        query = self.db.query(TrackedPersonRecord)
        if video_id is not None:
            query = query.filter(TrackedPersonRecord.video_id == video_id)
        return query.count()

    # ------------------------------------------------------------------
    # Historical faces
    # ------------------------------------------------------------------
    def create_face(
        self,
        track_pk_id: int,
        frame_number: int,
        timestamp: float,
        quality_score: float,
        confidence: float,
        image_path: str,
        box: Optional[list] = None,
        is_best: bool = False,
        embedding: Optional[FaceEmbedding] = None,
        **extra,
    ) -> HistoricalFaceRecord:
        record = HistoricalFaceRecord(
            track_id=track_pk_id,
            frame_number=int(frame_number),
            timestamp=float(timestamp),
            quality_score=float(quality_score),
            confidence=float(confidence),
            image_path=str(image_path),
            box=json.dumps([float(v) for v in box]) if box else None,
            is_best=bool(is_best),
        )
        self.db.add(record)
        self.db.flush()
        if embedding is not None:
            self.db.add(self._face_embedding(record.id, embedding))
        self.db.commit()
        self.db.refresh(record)
        return record

    @staticmethod
    def _face_embedding(face_id: int, embedding: FaceEmbedding) -> HistoricalEmbeddingRecord:
        record = HistoricalEmbeddingRecord(face_id=face_id, model=embedding.model_name)
        record.vector = embedding.vector_list
        return record

    def list_faces(self, track_pk_id: Optional[int] = None,
                   video_id: Optional[int] = None,
                   limit: int = 500, offset: int = 0) -> List[HistoricalFaceRecord]:
        query = self.db.query(HistoricalFaceRecord).options(
            joinedload(HistoricalFaceRecord.track_rel)
        )
        if track_pk_id is not None:
            query = query.filter(HistoricalFaceRecord.track_id == track_pk_id)
        if video_id is not None:
            query = query.join(TrackedPersonRecord).filter(
                TrackedPersonRecord.video_id == video_id
            )
        return query.order_by(HistoricalFaceRecord.quality_score.desc()) \
                    .offset(offset).limit(limit).all()

    def get_face(self, face_id: int) -> Optional[HistoricalFaceRecord]:
        return self.db.get(HistoricalFaceRecord, face_id)

    def count_faces(self, video_id: Optional[int] = None) -> int:
        query = self.db.query(HistoricalFaceRecord)
        if video_id is not None:
            query = query.join(TrackedPersonRecord).filter(
                TrackedPersonRecord.video_id == video_id
            )
        return query.count()

    # ------------------------------------------------------------------
    # Historical embeddings
    # ------------------------------------------------------------------
    def create_embedding(self, face_id: int, embedding: FaceEmbedding) -> HistoricalEmbeddingRecord:
        record = HistoricalEmbeddingRecord(face_id=face_id, model=embedding.model_name)
        record.vector = embedding.vector_list
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def list_embeddings(self, video_id: Optional[int] = None,
                        limit: int = 10000) -> List[HistoricalEmbeddingRecord]:
        query = self.db.query(HistoricalEmbeddingRecord).options(
            joinedload(HistoricalEmbeddingRecord.face_rel).joinedload(
                HistoricalFaceRecord.track_rel
            )
        )
        if video_id is not None:
            query = query.join(HistoricalFaceRecord).join(TrackedPersonRecord).filter(
                TrackedPersonRecord.video_id == video_id
            )
        return query.limit(limit).all()

    def count_embeddings(self, video_id: Optional[int] = None) -> int:
        query = self.db.query(HistoricalEmbeddingRecord)
        if video_id is not None:
            query = query.join(HistoricalFaceRecord).join(TrackedPersonRecord).filter(
                TrackedPersonRecord.video_id == video_id
            )
        return query.count()

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search_faces(
        self,
        video_id: Optional[int] = None,
        track_id: Optional[int] = None,
        timestamp_from: Optional[float] = None,
        timestamp_to: Optional[float] = None,
        camera_id: Optional[str] = None,
        date_from: Optional[datetime.datetime] = None,
        date_to: Optional[datetime.datetime] = None,
        min_quality: Optional[float] = None,
        limit: int = 100,
    ) -> List[HistoricalFaceRecord]:
        """
        Filter historical faces by video, track, timestamp, camera, date
        or minimum quality. Returns faces ordered by quality desc.
        """
        query = self.db.query(HistoricalFaceRecord).options(
            joinedload(HistoricalFaceRecord.track_rel).joinedload(
                TrackedPersonRecord.video_rel
            )
        )
        if track_id is not None:
            # track_id here can be either the PK or the tracker-assigned id;
            # resolve both to avoid surprises
            query = query.join(TrackedPersonRecord).filter(
                or_(
                    TrackedPersonRecord.id == track_id,
                    TrackedPersonRecord.track_id == track_id,
                )
            )
        elif video_id is not None:
            query = query.join(TrackedPersonRecord).filter(
                TrackedPersonRecord.video_id == video_id
            )
        if timestamp_from is not None:
            query = query.filter(HistoricalFaceRecord.timestamp >= timestamp_from)
        if timestamp_to is not None:
            query = query.filter(HistoricalFaceRecord.timestamp <= timestamp_to)
        if min_quality is not None:
            query = query.filter(HistoricalFaceRecord.quality_score >= min_quality)
        if camera_id is not None:
            query = query.join(TrackedPersonRecord).join(VideoRecord).filter(
                VideoRecord.camera_id == camera_id
            )
        if date_from is not None:
            query = query.join(TrackedPersonRecord).join(VideoRecord).filter(
                VideoRecord.created_at >= date_from
            )
        if date_to is not None:
            query = query.join(TrackedPersonRecord).join(VideoRecord).filter(
                VideoRecord.created_at <= date_to
            )
        return (
            query.order_by(HistoricalFaceRecord.quality_score.desc())
            .limit(limit)
            .all()
        )

    # ------------------------------------------------------------------
    # Analytics (Module: statistics)
    # ------------------------------------------------------------------
    def analytics(self) -> dict:
        total_videos = self.count_videos()
        processed = self.db.query(VideoRecord).filter(
            VideoRecord.processing_status == "completed"
        ).count()
        avg_time = self._avg_processing_seconds()
        persons = self.count_tracks()
        faces = self.count_faces()
        embeddings = self.count_embeddings()
        frames = self.count_frames()
        storage = self.db.query(func.sum(VideoRecord.file_size)).scalar() or 0
        return {
            "total_videos": total_videos,
            "processed_videos": processed,
            "total_persons": persons,
            "total_faces": faces,
            "total_embeddings": embeddings,
            "total_frames": frames,
            "average_processing_seconds": round(float(avg_time or 0.0), 2),
            "storage_bytes": int(storage),
        }

    def _avg_processing_seconds(self) -> Optional[float]:
        """Mean time between upload and completion in seconds.

        ``julianday`` is SQLite-specific; PostgreSQL computes the epoch of
        the datetime interval instead, so the query works on both engines.
        """
        is_postgres = self.db.bind is not None and self.db.bind.dialect.name == "postgresql"
        expr = _processing_time_expression(is_postgres=is_postgres)
        row = self.db.query(func.avg(expr)).filter(
            VideoRecord.processed_at.isnot(None)
        ).scalar()
        if row is None:
            return None
        return float(row) * 86400.0  # julianday difference is in days