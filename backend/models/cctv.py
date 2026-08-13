"""
ORM models for the Historical CCTV Analytics Engine (Sprint 4).

Tables
------
videos                - uploaded CCTV recordings + processing state
frames                - sampled frames retained by the smart extractor
tracked_persons       - ByteTrack identities across sampled frames
historical_faces      - best-quality face snapshot per person/frame
historical_embeddings - ArcFace embeddings linked to historical faces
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
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.database.session import Base


def _serialize_embedding(vector) -> str:
    return json.dumps([float(v) for v in vector])


def _deserialize_embedding(payload: Optional[str]):
    if not payload:
        return None
    return json.loads(payload)


class VideoRecord(Base):
    """One uploaded CCTV recording and its processing lifecycle."""
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(String(100), nullable=True, index=True)
    filename = Column(String(255), nullable=False)
    original_name = Column(String(255), nullable=True)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False, default=0)
    sha256 = Column(String(64), nullable=True, index=True)
    duration = Column(Float, nullable=True)          # seconds
    fps = Column(Float, nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    codec = Column(String(50), nullable=True)
    container = Column(String(20), nullable=True)

    # Processing lifecycle
    processing_status = Column(String(20), nullable=False, default="uploaded", index=True)
    # uploaded | queued | processing | paused | completed | failed | cancelled
    processing_progress = Column(Float, nullable=False, default=0.0)   # 0-100
    error_message = Column(Text, nullable=True)
    frame_count = Column(Integer, nullable=False, default=0)
    person_count = Column(Integer, nullable=False, default=0)
    face_count = Column(Integer, nullable=False, default=0)
    embedding_count = Column(Integer, nullable=False, default=0)

    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
    processed_at = Column(DateTime, nullable=True)

    frames = relationship("FrameRecord", back_populates="video_rel",
                          cascade="all, delete-orphan")
    tracks = relationship("TrackedPersonRecord", back_populates="video_rel",
                          cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "camera_id": self.camera_id,
            "filename": self.filename,
            "original_name": self.original_name,
            "file_size": self.file_size,
            "sha256": self.sha256,
            "duration": self.duration,
            "fps": self.fps,
            "resolution": {"width": self.width, "height": self.height}
            if self.width else None,
            "codec": self.codec,
            "container": self.container,
            "processing_status": self.processing_status,
            "processing_progress": self.processing_progress,
            "error_message": self.error_message,
            "frame_count": self.frame_count,
            "person_count": self.person_count,
            "face_count": self.face_count,
            "embedding_count": self.embedding_count,
            "created_at": self.created_at,
            "processed_at": self.processed_at,
        }


class FrameRecord(Base):
    """A single sampled frame retained for analysis/forensics."""
    __tablename__ = "frames"
    __table_args__ = (
        UniqueConstraint("video_id", "frame_number", name="uq_frames_video_frame"),
    )

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    frame_number = Column(Integer, nullable=False)     # 1-based source index
    timestamp = Column(Float, nullable=False)          # seconds into the video
    scene_change = Column(Boolean, nullable=False, default=False)
    motion_score = Column(Float, nullable=False, default=0.0)
    saved_path = Column(String(500), nullable=True)

    video_rel = relationship("VideoRecord", back_populates="frames")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "video_id": self.video_id,
            "frame_number": self.frame_number,
            "timestamp": self.timestamp,
            "scene_change": self.scene_change,
            "motion_score": self.motion_score,
            "saved_path": self.saved_path,
        }


class TrackedPersonRecord(Base):
    """A person identity maintained by ByteTrack across sampled frames."""
    __tablename__ = "tracked_persons"
    __table_args__ = (
        UniqueConstraint("video_id", "track_id", name="uq_tracks_video_track"),
    )

    id = Column(Integer, primary_key=True, index=True)
    video_id = Column(Integer, ForeignKey("videos.id", ondelete="CASCADE"), nullable=False, index=True)
    track_id = Column(Integer, nullable=False)          # tracker-assigned identity
    entry_timestamp = Column(Float, nullable=False)     # first appearance (s)
    exit_timestamp = Column(Float, nullable=True)       # last appearance (s)
    first_seen = Column(Integer, nullable=False)        # first frame number
    last_seen = Column(Integer, nullable=False)         # last frame number
    frames_count = Column(Integer, nullable=False, default=0)
    # Movement timeline: list of {"frame": n, "timestamp": s, "x":.., "y":.., "w":.., "h":..}
    movement = Column(Text, nullable=False, default="[]")
    best_face_id = Column(Integer, nullable=True)       # historical_faces.id

    video_rel = relationship("VideoRecord", back_populates="tracks")
    faces = relationship("HistoricalFaceRecord", back_populates="track_rel",
                         cascade="all, delete-orphan")

    @property
    def movement_list(self) -> list:
        try:
            return json.loads(self.movement) if self.movement else []
        except (ValueError, TypeError):
            return []

    @movement_list.setter
    def movement_list(self, value: list) -> None:
        self.movement = json.dumps(value)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "video_id": self.video_id,
            "track_id": self.track_id,
            "entry_timestamp": self.entry_timestamp,
            "exit_timestamp": self.exit_timestamp,
            "duration": (self.exit_timestamp - self.entry_timestamp)
            if self.exit_timestamp is not None else None,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "frames_count": self.frames_count,
            "best_face_id": self.best_face_id,
        }


class HistoricalFaceRecord(Base):
    """A face snapshot of a tracked person at a specific frame."""
    __tablename__ = "historical_faces"

    id = Column(Integer, primary_key=True, index=True)
    track_id = Column(Integer, ForeignKey("tracked_persons.id", ondelete="CASCADE"),
                      nullable=False, index=True)
    frame_number = Column(Integer, nullable=False)
    timestamp = Column(Float, nullable=False)
    quality_score = Column(Float, nullable=False, default=0.0)
    confidence = Column(Float, nullable=False, default=0.0)
    image_path = Column(String(500), nullable=False)
    box = Column(String(200), nullable=True)   # JSON [x, y, w, h]
    is_best = Column(Boolean, nullable=False, default=False)

    track_rel = relationship("TrackedPersonRecord", back_populates="faces")
    embeddings = relationship("HistoricalEmbeddingRecord", back_populates="face_rel",
                              cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        embedding = self.embeddings[0] if self.embeddings else None
        return {
            "id": self.id,
            "track_id": self.track_id,
            "frame_number": self.frame_number,
            "timestamp": self.timestamp,
            "quality_score": self.quality_score,
            "confidence": self.confidence,
            "image_path": self.image_path,
            "box": json.loads(self.box) if self.box else None,
            "is_best": self.is_best,
            "embedding_id": embedding.id if embedding else None,
            "embedding_model": embedding.model if embedding else None,
        }


class HistoricalEmbeddingRecord(Base):
    """ArcFace embedding of a historical face, searchable by similarity."""
    __tablename__ = "historical_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    face_id = Column(Integer, ForeignKey("historical_faces.id", ondelete="CASCADE"),
                     nullable=False, index=True)
    embedding = Column(Text, nullable=False)
    model = Column(String(100), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    face_rel = relationship("HistoricalFaceRecord", back_populates="embeddings")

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
            "model": self.model,
            "created_at": self.created_at,
        }