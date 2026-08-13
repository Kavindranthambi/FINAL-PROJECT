"""
ORM models for the Live Camera Monitoring Engine (Sprint 5).

Tables
------
cameras          - camera configuration (USB / IP / RTSP / DEMO)
camera_sessions  - one monitoring session per camera start/stop
live_tracks      - ByteTrack identities observed during a session
live_faces       - best-quality face snapshots per tracked person
live_embeddings  - ArcFace embeddings generated for live faces
live_matches     - candidate database matches per embedded face
alerts           - potential-match alerts awaiting investigator review
"""
import datetime
import json
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from backend.database.session import Base

CAMERA_STATUS_ONLINE = "online"
CAMERA_STATUS_OFFLINE = "offline"
CAMERA_STATUS_DISABLED = "disabled"
CAMERA_STATUS_ERROR = "error"

CAMERA_TYPE_USB = "USB"
CAMERA_TYPE_IP = "IP"
CAMERA_TYPE_RTSP = "RTSP"
CAMERA_TYPE_DEMO = "DEMO"

SESSION_STATUS_RUNNING = "running"
SESSION_STATUS_ENDED = "ended"
SESSION_STATUS_ERROR = "error"

ALERT_STATUS_NEW = "NEW"
ALERT_STATUS_REVIEWING = "REVIEWING"
ALERT_STATUS_CONFIRMED = "CONFIRMED"
ALERT_STATUS_REJECTED = "REJECTED"


def _serialize_embedding(vector) -> str:
    return json.dumps([float(v) for v in vector])


def _deserialize_embedding(payload: Optional[str]):
    if not payload:
        return None
    return json.loads(payload)


class CameraRecord(Base):
    """Configuration of one camera monitored by the live engine."""
    __tablename__ = "cameras"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    type = Column(String(10), nullable=False, default=CAMERA_TYPE_USB, index=True)
    source = Column(String(500), nullable=False)
    username = Column(String(120), nullable=True)
    password_enc = Column(Text, nullable=True)      # Fernet-encrypted credentials
    location = Column(String(255), nullable=True)
    resolution = Column(String(50), nullable=True)  # "1920x1080" or empty for auto
    fps = Column(Integer, nullable=True)            # target capture FPS
    status = Column(String(20), nullable=False, default=CAMERA_STATUS_DISABLED, index=True)
    enabled = Column(Boolean, nullable=False, default=True)
    last_error = Column(String(500), nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow,
                        onupdate=datetime.datetime.utcnow, nullable=False)

    sessions = relationship("CameraSessionRecord", back_populates="camera_rel",
                            cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "source": self.source,
            "username": self.username,
            "location": self.location,
            "resolution": self.resolution,
            "fps": self.fps,
            "status": self.status,
            "enabled": self.enabled,
            "last_error": self.last_error,
            "last_seen_at": self.last_seen_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class CameraSessionRecord(Base):
    """A single monitoring session of a camera (start -> stop)."""
    __tablename__ = "camera_sessions"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    started_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    stopped_at = Column(DateTime, nullable=True)
    fps = Column(Float, nullable=True)               # observed average FPS
    frames_processed = Column(Integer, nullable=False, default=0)
    frames_dropped = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default=SESSION_STATUS_RUNNING, index=True)
    error_message = Column(Text, nullable=True)

    camera_rel = relationship("CameraRecord", back_populates="sessions")
    tracks = relationship("LiveTrackRecord", back_populates="session_rel",
                          cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "started_at": self.started_at,
            "stopped_at": self.stopped_at,
            "fps": self.fps,
            "frames_processed": self.frames_processed,
            "frames_dropped": self.frames_dropped,
            "status": self.status,
            "error_message": self.error_message,
        }


class LiveTrackRecord(Base):
    """One person identity maintained by ByteTrack during a session."""
    __tablename__ = "live_tracks"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    session_id = Column(Integer, ForeignKey("camera_sessions.id", ondelete="CASCADE"),
                        nullable=False, index=True)
    track_id = Column(Integer, nullable=False)       # tracker-assigned identity
    first_seen = Column(Float, nullable=False)       # epoch seconds
    last_seen = Column(Float, nullable=True)
    observations = Column(Integer, nullable=False, default=0)
    status = Column(String(20), nullable=False, default="active", index=True)
    best_face_id = Column(Integer, nullable=True)    # live_faces.id

    session_rel = relationship("CameraSessionRecord", back_populates="tracks")
    faces = relationship("LiveFaceRecord", back_populates="track_rel",
                         cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "session_id": self.session_id,
            "track_id": self.track_id,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "observations": self.observations,
            "status": self.status,
            "best_face_id": self.best_face_id,
        }


class LiveFaceRecord(Base):
    """A best-quality face snapshot of a live tracked person."""
    __tablename__ = "live_faces"

    id = Column(Integer, primary_key=True, index=True)
    track_id = Column(Integer, ForeignKey("live_tracks.id", ondelete="CASCADE"),
                      nullable=False, index=True)
    frame_number = Column(Integer, nullable=False)
    timestamp = Column(Float, nullable=False)        # epoch seconds
    quality_score = Column(Float, nullable=False, default=0.0)
    confidence = Column(Float, nullable=False, default=0.0)
    image_path = Column(String(500), nullable=True)
    box = Column(String(200), nullable=True)         # JSON [x, y, w, h]

    track_rel = relationship("LiveTrackRecord", back_populates="faces")
    embeddings = relationship("LiveEmbeddingRecord", back_populates="face_rel",
                              cascade="all, delete-orphan")
    matches = relationship("LiveMatchRecord", back_populates="face_rel",
                           cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "track_id": self.track_id,
            "frame_number": self.frame_number,
            "timestamp": self.timestamp,
            "quality_score": self.quality_score,
            "confidence": self.confidence,
            "image_path": self.image_path,
            "box": json.loads(self.box) if self.box else None,
        }


class LiveEmbeddingRecord(Base):
    """ArcFace embedding of a live face, used for database search."""
    __tablename__ = "live_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    face_id = Column(Integer, ForeignKey("live_faces.id", ondelete="CASCADE"),
                     nullable=False, index=True)
    embedding = Column(Text, nullable=False)
    model_name = Column(String(100), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    face_rel = relationship("LiveFaceRecord", back_populates="embeddings")

    @property
    def vector(self) -> Optional[list]:
        return _deserialize_embedding(self.embedding)

    @vector.setter
    def vector(self, value) -> None:
        self.embedding = _serialize_embedding(value)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "face_id": self.face_id,
            "model_name": self.model_name,
            "created_at": self.created_at,
        }


class LiveMatchRecord(Base):
    """A candidate database match for one embedded live face."""
    __tablename__ = "live_matches"

    id = Column(Integer, primary_key=True, index=True)
    face_id = Column(Integer, ForeignKey("live_faces.id", ondelete="CASCADE"),
                     nullable=False, index=True)
    matched_person_id = Column(Integer, nullable=True)   # criminals.id
    matched_source = Column(String(20), nullable=False)  # criminal | historical
    matched_name = Column(String(200), nullable=True)
    ref_id = Column(Integer, nullable=True)              # face_embeddings.id / historical_embeddings.id
    similarity_score = Column(Float, nullable=False, default=0.0)
    distance = Column(Float, nullable=False, default=0.0)
    confidence_band = Column(String(20), nullable=False, default="NO_MATCH")
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    face_rel = relationship("LiveFaceRecord", back_populates="matches")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "face_id": self.face_id,
            "matched_person_id": self.matched_person_id,
            "matched_source": self.matched_source,
            "matched_name": self.matched_name,
            "ref_id": self.ref_id,
            "similarity_score": self.similarity_score,
            "distance": self.distance,
            "confidence_band": self.confidence_band,
            "created_at": self.created_at,
        }


class AlertRecord(Base):
    """A potential match awaiting investigator verification."""
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"),
                       nullable=False, index=True)
    track_id = Column(Integer, ForeignKey("live_tracks.id", ondelete="CASCADE"),
                      nullable=False, index=True)
    matched_person_id = Column(Integer, nullable=True, index=True)
    matched_source = Column(String(20), nullable=False, default="criminal")
    matched_name = Column(String(200), nullable=True)
    similarity_score = Column(Float, nullable=False, default=0.0)
    confidence_band = Column(String(20), nullable=False, default="LOW_CONFIDENCE")
    observation_count = Column(Integer, nullable=False, default=1)
    snapshot_path = Column(String(500), nullable=True)
    status = Column(String(20), nullable=False, default=ALERT_STATUS_NEW, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    reviewed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)

    camera_rel = relationship("CameraRecord")
    track_rel = relationship("LiveTrackRecord")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "track_id": self.track_id,
            "matched_person_id": self.matched_person_id,
            "matched_source": self.matched_source,
            "matched_name": self.matched_name,
            "similarity_score": self.similarity_score,
            "confidence_band": self.confidence_band,
            "observation_count": self.observation_count,
            "snapshot_path": self.snapshot_path,
            "status": self.status,
            "created_at": self.created_at,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at,
            "review_note": self.review_note,
        }