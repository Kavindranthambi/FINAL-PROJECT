"""
Repositories for the Live Camera Monitoring Engine (Sprint 5).

Follows the BaseRepository pattern used across the project; each repo
owns one ORM model and exposes domain queries used by the engine and
the HTTP service layer.
"""
from __future__ import annotations

import datetime
from typing import List, Optional

from sqlalchemy.orm import Session, joinedload

from backend.config.config import settings
from backend.models.live_camera import (
    ALERT_STATUS_NEW,
    ALERT_STATUS_REVIEWING,
    AlertRecord,
    CameraRecord,
    CameraSessionRecord,
    LiveEmbeddingRecord,
    LiveFaceRecord,
    LiveMatchRecord,
    LiveTrackRecord,
)
from backend.repositories.base import BaseRepository


class CameraRepository(BaseRepository[CameraRecord]):
    def __init__(self, db: Session):
        super().__init__(CameraRecord, db)

    def get_by_name(self, name: str) -> Optional[CameraRecord]:
        return self.db.query(CameraRecord).filter(
            CameraRecord.name == name
        ).first()

    def list_enabled(self) -> List[CameraRecord]:
        return self.db.query(CameraRecord).filter(
            CameraRecord.enabled.is_(True)
        ).order_by(CameraRecord.id.asc()).all()

    def list_all(self, page: int = 1, size: int = 100) -> dict:
        query = self.db.query(CameraRecord).order_by(CameraRecord.id.asc())
        total = query.count()
        items = query.offset((page - 1) * size).limit(size).all()
        return {"total": total, "items": items}

    def set_status(self, camera_id: int, status: str,
                   error: Optional[str] = None) -> None:
        camera = self.get_by_id(camera_id)
        if camera is None:
            return
        camera.status = status
        camera.last_error = error
        if status == "online":
            camera.last_seen_at = datetime.datetime.utcnow()
        self.db.commit()

    def set_error(self, camera_id: int, error: str) -> None:
        camera = self.get_by_id(camera_id)
        if camera is None:
            return
        camera.status = "error"
        camera.last_error = error
        self.db.commit()


class CameraSessionRepository(BaseRepository[CameraSessionRecord]):
    def __init__(self, db: Session):
        super().__init__(CameraSessionRecord, db)

    def start_session(self, camera_id: int) -> CameraSessionRecord:
        return self.create({
            "camera_id": camera_id,
            "status": "running",
            "started_at": datetime.datetime.utcnow(),
        })

    def end_session(self, session_id: int, fps: Optional[float],
                    frames_processed: int, frames_dropped: int,
                    status: str = "ended",
                    error: Optional[str] = None) -> None:
        session = self.get_by_id(session_id)
        if session is None:
            return
        session.stopped_at = datetime.datetime.utcnow()
        session.fps = fps
        session.frames_processed = frames_processed
        session.frames_dropped = frames_dropped
        session.status = status
        session.error_message = error
        self.db.commit()

    def active_session(self, camera_id: int) -> Optional[CameraSessionRecord]:
        return (
            self.db.query(CameraSessionRecord)
            .filter(CameraSessionRecord.camera_id == camera_id,
                    CameraSessionRecord.status == "running")
            .order_by(CameraSessionRecord.id.desc())
            .first()
        )


class LiveTrackRepository(BaseRepository[LiveTrackRecord]):
    def __init__(self, db: Session):
        super().__init__(LiveTrackRecord, db)

    def create_track(self, camera_id: int, session_id: int, track_id: int,
                     first_seen: float) -> LiveTrackRecord:
        return self.create({
            "camera_id": camera_id,
            "session_id": session_id,
            "track_id": track_id,
            "first_seen": first_seen,
            "last_seen": first_seen,
            "status": "active",
        })

    def end_track(self, track_pk: int, last_seen: float) -> None:
        track = self.get_by_id(track_pk)
        if track is None:
            return
        track.last_seen = last_seen
        track.status = "ended"
        self.db.commit()

    def end_all(self, session_id: int, last_seen: float) -> None:
        tracks = (
            self.db.query(LiveTrackRecord)
            .filter(LiveTrackRecord.session_id == session_id,
                    LiveTrackRecord.status == "active")
            .all()
        )
        for track in tracks:
            track.last_seen = last_seen
            track.status = "ended"
        self.db.commit()

    def list_for_session(self, session_id: int) -> List[LiveTrackRecord]:
        return (
            self.db.query(LiveTrackRecord)
            .filter(LiveTrackRecord.session_id == session_id)
            .order_by(LiveTrackRecord.track_id.asc())
            .all()
        )

    def list_for_camera(self, camera_id: int, limit: int = 200) -> List[LiveTrackRecord]:
        return (
            self.db.query(LiveTrackRecord)
            .filter(LiveTrackRecord.camera_id == camera_id)
            .order_by(LiveTrackRecord.id.desc())
            .limit(limit)
            .all()
        )


class LiveFaceRepository(BaseRepository[LiveFaceRecord]):
    def __init__(self, db: Session):
        super().__init__(LiveFaceRecord, db)

    def create_face(self, track_pk: int, frame_number: int, timestamp: float,
                    quality_score: float, confidence: float,
                    image_path: Optional[str], box: Optional[str]) -> LiveFaceRecord:
        return self.create({
            "track_id": track_pk,
            "frame_number": frame_number,
            "timestamp": timestamp,
            "quality_score": quality_score,
            "confidence": confidence,
            "image_path": image_path,
            "box": box,
        })

    def list_for_camera(self, camera_id: int, limit: int = 200) -> List[LiveFaceRecord]:
        return (
            self.db.query(LiveFaceRecord)
            .join(LiveTrackRecord, LiveTrackRecord.id == LiveFaceRecord.track_id)
            .filter(LiveTrackRecord.camera_id == camera_id)
            .order_by(LiveFaceRecord.id.desc())
            .limit(limit)
            .all()
        )


class LiveEmbeddingRepository(BaseRepository[LiveEmbeddingRecord]):
    def __init__(self, db: Session):
        super().__init__(LiveEmbeddingRecord, db)

    def create_embedding(self, face_id: int, vector, model_name: str) -> LiveEmbeddingRecord:
        record = LiveEmbeddingRecord(face_id=face_id, model_name=model_name)
        record.vector = vector
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record


class LiveMatchRepository(BaseRepository[LiveMatchRecord]):
    def __init__(self, db: Session):
        super().__init__(LiveMatchRecord, db)

    def create_match(self, face_id: int, candidate: dict) -> LiveMatchRecord:
        return self.create({
            "face_id": face_id,
            "matched_person_id": candidate.get("matched_person_id"),
            "matched_source": candidate.get("matched_source", "criminal"),
            "matched_name": candidate.get("matched_name"),
            "ref_id": candidate.get("ref_id"),
            "similarity_score": candidate.get("similarity_score", 0.0),
            "distance": candidate.get("distance", 0.0),
            "confidence_band": candidate.get("confidence_band", "NO_MATCH"),
        })

    def list_for_camera(self, camera_id: int, limit: int = 200) -> List[LiveMatchRecord]:
        return (
            self.db.query(LiveMatchRecord)
            .join(LiveFaceRecord, LiveFaceRecord.id == LiveMatchRecord.face_id)
            .join(LiveTrackRecord, LiveTrackRecord.id == LiveFaceRecord.track_id)
            .filter(LiveTrackRecord.camera_id == camera_id)
            .order_by(LiveMatchRecord.id.desc())
            .limit(limit)
            .all()
        )


class AlertRepository(BaseRepository[AlertRecord]):
    """Repository for AlertRecord with dedup + review helpers."""

    def __init__(self, db: Session):
        super().__init__(AlertRecord, db)
        self.min_observations = settings.LIVE_MIN_OBSERVATIONS

    def create_alert(self, **kwargs) -> AlertRecord:
        return self.create(kwargs)

    def has_active_alert(self, camera_id: int, track_pk: int,
                         person_id: int) -> bool:
        return (
            self.db.query(AlertRecord)
            .filter(AlertRecord.camera_id == camera_id,
                    AlertRecord.track_id == track_pk,
                    AlertRecord.matched_person_id == person_id,
                    AlertRecord.status.in_([ALERT_STATUS_NEW, ALERT_STATUS_REVIEWING]))
            .first()
        ) is not None

    def has_active_alert_source(self, camera_id: int, track_pk: int,
                                source: str) -> bool:
        return (
            self.db.query(AlertRecord)
            .filter(AlertRecord.camera_id == camera_id,
                    AlertRecord.track_id == track_pk,
                    AlertRecord.matched_source == source,
                    AlertRecord.status.in_([ALERT_STATUS_NEW, ALERT_STATUS_REVIEWING]))
            .first()
        ) is not None

    def list_alerts(self, camera_id: Optional[int] = None,
                    status: Optional[str] = None,
                    page: int = 1, size: int = 50) -> dict:
        query = self.db.query(AlertRecord).order_by(AlertRecord.id.desc())
        if camera_id is not None:
            query = query.filter(AlertRecord.camera_id == camera_id)
        if status:
            query = query.filter(AlertRecord.status == status)
        total = query.count()
        items = query.offset((page - 1) * size).limit(size).all()
        return {"total": total, "items": items}