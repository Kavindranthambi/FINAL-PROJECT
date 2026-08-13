"""
ProcessingLogRepository - persistence for the AI processing audit trail.

Records one immutable row per AI pipeline invocation so operators can
audit inference cost, model usage and failures across all future
modules (CCTV, Live Camera, Witness AI, Evidence Fusion).
"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.orm import Session

from backend.models.processing_log import ProcessingLogRecord
from backend.repositories.base import BaseRepository
from backend.utils.logger import logger


class ProcessingLogRepository(BaseRepository[ProcessingLogRecord]):
    """Insert + audit-trail queries over the `processing_logs` table."""

    def __init__(self, db: Session):
        super().__init__(ProcessingLogRecord, db)

    # ------------------------------------------------------------------
    def create_log(
        self,
        endpoint: str,
        latency_ms: float,
        image_size: Optional[tuple] = None,      # (width, height)
        face_count: int = 0,
        quality_score: Optional[float] = None,
        detector_model: Optional[str] = None,
        recognition_model: Optional[str] = None,
        device: Optional[str] = None,
        image_id: Optional[int] = None,
        criminal_id: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> Optional[ProcessingLogRecord]:
        """Persist one processing log row. Never raises - audit must be
        best-effort so a logging failure cannot break a live request."""
        try:
            record = ProcessingLogRecord(
                endpoint=endpoint,
                latency_ms=float(latency_ms),
                image_width=image_size[0] if image_size else None,
                image_height=image_size[1] if image_size else None,
                face_count=int(face_count),
                quality_score=float(quality_score) if quality_score is not None else None,
                detector_model=detector_model,
                recognition_model=recognition_model,
                device=device,
                image_id=image_id,
                criminal_id=criminal_id,
                error_message=error_message,
            )
            self.db.add(record)
            self.db.commit()
            self.db.refresh(record)
            return record
        except Exception as exc:  # pragma: no cover - best effort
            self.db.rollback()
            logger.warning("Processing log persistence failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    def list_logs(
        self,
        endpoint: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[ProcessingLogRecord]:
        """Recent audit entries, newest first."""
        query = self.db.query(ProcessingLogRecord)
        if endpoint:
            query = query.filter(ProcessingLogRecord.endpoint == endpoint)
        return (
            query.order_by(ProcessingLogRecord.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count_logs(self, endpoint: Optional[str] = None) -> int:
        query = self.db.query(ProcessingLogRecord)
        if endpoint:
            query = query.filter(ProcessingLogRecord.endpoint == endpoint)
        return query.count()
