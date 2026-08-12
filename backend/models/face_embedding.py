"""
ORM models for the embedding database (Sprint 3 - AI Face Engine).

Tables
------
face_embeddings     - one row per stored embedding (enrollment records)
embedding_metadata  - quality/pose/provenance metadata per embedding
"""
import datetime
import json
from typing import Optional

from sqlalchemy import (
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


def _serialize_vector(vector) -> str:
    """Serialize a numpy/list embedding vector into a portable JSON string."""
    return json.dumps([float(v) for v in vector])


def _deserialize_vector(payload: Optional[str]):
    if not payload:
        return None
    return json.loads(payload)


class FaceEmbeddingRecord(Base):
    """
    Persistent embedding row. One record per face enrollment.

    The vector is stored as JSON text so the schema stays portable
    across SQLite / PostgreSQL and can be migrated to pgvector by
    casting to ::vector later.
    """
    __tablename__ = "face_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    criminal_id = Column(
        Integer,
        ForeignKey("criminals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    embedding_vector = Column(Text, nullable=False)
    model_name = Column(String(100), nullable=False, index=True)
    image_id = Column(Integer, ForeignKey("criminal_images.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    metadata_record = relationship(
        "EmbeddingMetadataRecord",
        back_populates="embedding_rel",
        uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def vector(self) -> Optional[list]:
        return _deserialize_vector(self.embedding_vector)

    @vector.setter
    def vector(self, value) -> None:
        self.embedding_vector = _serialize_vector(value)


class EmbeddingMetadataRecord(Base):
    """
    One-to-one quality & provenance metadata for a face_embeddings row.

    Stores the quality report captured at enrollment time so the index
    can surface "quality", "pose" and "duplicate" signals during search.
    """
    __tablename__ = "embedding_metadata"
    __table_args__ = (UniqueConstraint("embedding_id", name="uq_embedding_metadata_embedding_id"),)

    id = Column(Integer, primary_key=True, index=True)
    embedding_id = Column(
        Integer,
        ForeignKey("face_embeddings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    image_id = Column(Integer, nullable=True)
    quality_score = Column(Float, nullable=False, default=0.0)
    blur_score = Column(Float, nullable=False, default=0.0)
    brightness = Column(Float, nullable=False, default=0.0)
    sharpness = Column(Float, nullable=False, default=0.0)
    resolution = Column(Integer, nullable=False, default=0)
    pose_yaw = Column(Float, nullable=False, default=0.0)
    pose_pitch = Column(Float, nullable=False, default=0.0)
    pose_roll = Column(Float, nullable=False, default=0.0)
    detection_confidence = Column(Float, nullable=False, default=0.0)
    detector_model = Column(String(100), nullable=True)
    is_occluded = Column(Integer, nullable=False, default=0)
    is_duplicate = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    embedding_rel = relationship("FaceEmbeddingRecord", back_populates="metadata_record")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "embedding_id": self.embedding_id,
            "image_id": self.image_id,
            "quality_score": self.quality_score,
            "blur_score": self.blur_score,
            "brightness": self.brightness,
            "sharpness": self.sharpness,
            "resolution": self.resolution,
            "pose": {
                "yaw": self.pose_yaw,
                "pitch": self.pose_pitch,
                "roll": self.pose_roll,
            },
            "detection_confidence": self.detection_confidence,
            "detector_model": self.detector_model,
            "is_occluded": bool(self.is_occluded),
            "is_duplicate": bool(self.is_duplicate),
            "created_at": self.created_at,
        }
