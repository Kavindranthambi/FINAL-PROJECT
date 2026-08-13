"""
ORM model for the AI processing audit trail (Sprint 3 - AI Face Engine).

Table: processing_logs

One row per AI pipeline invocation (detect / align / preprocess /
embedding / quality / extract / compare / index / search). Records
timings, models, device and outcome so every future module
(CCTV, Live Camera, Witness AI, Evidence Fusion) can be audited.
"""
import datetime
from typing import Optional

from sqlalchemy import Column, DateTime, Float, Integer, String, Text

from backend.database.session import Base


class ProcessingLogRecord(Base):
    """Immutable audit row capturing one AI processing run."""
    __tablename__ = "processing_logs"

    id = Column(Integer, primary_key=True, index=True)
    endpoint = Column(String(50), nullable=False, index=True)      # e.g. detect / embedding / search
    image_id = Column(Integer, nullable=True, index=True)          # provenance when available
    criminal_id = Column(Integer, nullable=True, index=True)        # enrollment target
    image_width = Column(Integer, nullable=True)
    image_height = Column(Integer, nullable=True)
    face_count = Column(Integer, nullable=False, default=0)
    quality_score = Column(Float, nullable=True)
    detector_model = Column(String(100), nullable=True)
    recognition_model = Column(String(100), nullable=True)
    device = Column(String(50), nullable=True)
    latency_ms = Column(Float, nullable=False, default=0.0)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "endpoint": self.endpoint,
            "image_id": self.image_id,
            "criminal_id": self.criminal_id,
            "image_size": (
                {"width": self.image_width, "height": self.image_height}
                if self.image_width is not None else None
            ),
            "face_count": self.face_count,
            "quality_score": self.quality_score,
            "detector_model": self.detector_model,
            "recognition_model": self.recognition_model,
            "device": self.device,
            "latency_ms": self.latency_ms,
            "error_message": self.error_message,
            "created_at": self.created_at,
        }
