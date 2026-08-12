"""
EmbeddingRepository - persistence layer for the embedding database.

Implements insert / delete / update / search over the
`face_embeddings` and `embedding_metadata` tables and converts ORM
rows into the engine's domain objects (:class:`FaceIndexEntry`,
:class:`FaceEmbedding`).
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from backend.ai.face_engine.models.schemas import FaceEmbedding, FaceIndexEntry
from backend.models.criminal import Criminal
from backend.models.face_embedding import (
    EmbeddingMetadataRecord,
    FaceEmbeddingRecord,
)
from backend.repositories.base import BaseRepository
from backend.utils.exceptions import ValidationError
from backend.utils.logger import logger


class EmbeddingRepository(BaseRepository[FaceEmbeddingRecord]):
    """CRUD + bulk access over face_embeddings / embedding_metadata."""

    def __init__(self, db: Session):
        super().__init__(FaceEmbeddingRecord, db)

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------
    def create_embedding(
        self,
        criminal_id: int,
        embedding: FaceEmbedding,
        image_id: Optional[int] = None,
        quality_metadata: Optional[dict] = None,
    ) -> FaceEmbeddingRecord:
        """Persist an embedding plus optional quality metadata atomically."""
        record = FaceEmbeddingRecord(
            criminal_id=criminal_id,
            model_name=embedding.model_name,
            image_id=image_id,
        )
        record.vector = embedding.vector_list
        self.db.add(record)
        self.db.flush()

        if quality_metadata:
            self.db.add(self._metadata_from_dict(record.id, quality_metadata))

        self.db.commit()
        self.db.refresh(record)
        logger.debug(
            "Embedding created | id=%d | criminal=%d | model=%s | dim=%d",
            record.id, criminal_id, embedding.model_name, embedding.dimension,
        )
        return record

    def create_many_embeddings(
        self,
        criminal_id: int,
        embeddings: List[FaceEmbedding],
        image_id: Optional[int] = None,
        quality_metadata_list: Optional[List[Optional[dict]]] = None,
    ) -> List[FaceEmbeddingRecord]:
        """Persist several embeddings for one criminal in a single commit."""
        records = []
        for i, embedding in enumerate(embeddings):
            record = FaceEmbeddingRecord(
                criminal_id=criminal_id,
                model_name=embedding.model_name,
                image_id=image_id,
            )
            record.vector = embedding.vector_list
            self.db.add(record)
            self.db.flush()
            if quality_metadata_list and i < len(quality_metadata_list) and quality_metadata_list[i]:
                self.db.add(
                    self._metadata_from_dict(record.id, quality_metadata_list[i])
                )
            records.append(record)
        self.db.commit()
        for record in records:
            self.db.refresh(record)
        return records

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------
    def get_embedding(self, embedding_id: int) -> Optional[FaceEmbeddingRecord]:
        return (
            self.db.query(FaceEmbeddingRecord)
            .options(joinedload(FaceEmbeddingRecord.metadata_record))
            .filter(FaceEmbeddingRecord.id == embedding_id)
            .first()
        )

    def get_by_criminal(self, criminal_id: int) -> List[FaceEmbeddingRecord]:
        return (
            self.db.query(FaceEmbeddingRecord)
            .options(joinedload(FaceEmbeddingRecord.metadata_record))
            .filter(FaceEmbeddingRecord.criminal_id == criminal_id)
            .order_by(desc(FaceEmbeddingRecord.created_at))
            .all()
        )

    def count_all(self) -> int:
        return self.db.query(FaceEmbeddingRecord).count()

    def get_all_entries(self) -> List[FaceIndexEntry]:
        """Load every embedding as an index entry (used for index rebuild)."""
        rows = (
            self.db.query(FaceEmbeddingRecord)
            .options(joinedload(FaceEmbeddingRecord.metadata_record))
            .all()
        )
        entries: List[FaceIndexEntry] = []
        for row in rows:
            vector = row.vector
            if not vector:
                continue
            entries.append(
                FaceIndexEntry(
                    id=row.id,
                    criminal_id=row.criminal_id,
                    image_id=row.image_id,
                    vector=np.asarray(vector, dtype=np.float32),
                    model_name=row.model_name,
                    metadata=self._metadata_payload(row),
                )
            )
        return entries

    def get_all_vectors(self) -> List[np.ndarray]:
        rows = self.db.query(FaceEmbeddingRecord.embedding_vector).all()
        vectors = []
        for (payload,) in rows:
            import json
            try:
                vectors.append(np.asarray(json.loads(payload), dtype=np.float32))
            except (ValueError, TypeError):
                continue
        return vectors

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------
    def update_embedding_vector(
        self, embedding_id: int, embedding: FaceEmbedding
    ) -> Optional[FaceEmbeddingRecord]:
        """Replace the stored vector (re-enrollment after model upgrade)."""
        record = self.get_embedding(embedding_id)
        if not record:
            return None
        record.vector = embedding.vector_list
        record.model_name = embedding.model_name
        self.db.commit()
        self.db.refresh(record)
        return record

    def update_metadata(self, embedding_id: int, metadata: dict) -> Optional[EmbeddingMetadataRecord]:
        record = (
            self.db.query(EmbeddingMetadataRecord)
            .filter(EmbeddingMetadataRecord.embedding_id == embedding_id)
            .first()
        )
        if not record:
            record = EmbeddingMetadataRecord(embedding_id=embedding_id)
            self.db.add(record)
        for key, value in metadata.items():
            if hasattr(record, key) and value is not None:
                setattr(record, key, value)
        self.db.commit()
        self.db.refresh(record)
        return record

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------
    def delete_embedding(self, embedding_id: int) -> bool:
        record = self.get_embedding(embedding_id)
        if not record:
            return False
        self.db.delete(record)  # cascades metadata via relationship
        self.db.commit()
        return True

    def delete_by_criminal(self, criminal_id: int) -> int:
        result = (
            self.db.query(FaceEmbeddingRecord)
            .filter(FaceEmbeddingRecord.criminal_id == criminal_id)
            .delete(synchronize_session=False)
        )
        self.db.commit()
        return result

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------
    def assert_criminal_exists(self, criminal_id: int) -> None:
        exists = self.db.query(Criminal.id).filter(Criminal.id == criminal_id).first()
        if not exists:
            raise ValidationError(f"Criminal record with ID {criminal_id} does not exist")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _metadata_from_dict(embedding_id: int, data: dict) -> EmbeddingMetadataRecord:
        return EmbeddingMetadataRecord(
            embedding_id=embedding_id,
            image_id=data.get("image_id"),
            quality_score=data.get("quality_score", 0.0),
            blur_score=data.get("blur_score", 0.0),
            brightness=data.get("brightness", 0.0),
            sharpness=data.get("sharpness", 0.0),
            resolution=data.get("resolution", 0),
            pose_yaw=data.get("pose", {}).get("yaw", 0.0) if isinstance(data.get("pose"), dict) else 0.0,
            pose_pitch=data.get("pose", {}).get("pitch", 0.0) if isinstance(data.get("pose"), dict) else 0.0,
            pose_roll=data.get("pose", {}).get("roll", 0.0) if isinstance(data.get("pose"), dict) else 0.0,
            detection_confidence=data.get("detection_confidence", 0.0),
            detector_model=data.get("detector_model"),
            is_occluded=int(bool(data.get("is_occluded", False))),
            is_duplicate=int(bool(data.get("is_duplicate", False))),
        )

    @staticmethod
    def _metadata_payload(row: FaceEmbeddingRecord) -> dict:
        meta = row.metadata_record
        if not meta:
            return {}
        return {
            "quality_score": meta.quality_score,
            "blur_score": meta.blur_score,
            "brightness": meta.brightness,
            "sharpness": meta.sharpness,
            "resolution": meta.resolution,
            "pose": {
                "yaw": meta.pose_yaw,
                "pitch": meta.pose_pitch,
                "roll": meta.pose_roll,
            },
            "detection_confidence": meta.detection_confidence,
            "detector_model": meta.detector_model,
            "is_occluded": bool(meta.is_occluded),
            "is_duplicate": bool(meta.is_duplicate),
        }
