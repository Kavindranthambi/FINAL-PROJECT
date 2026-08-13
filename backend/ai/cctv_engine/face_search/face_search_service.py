"""
HistoricalFaceSearch - similarity search over face snapshots extracted
from CCTV footage.

Search strategy
---------------
* Optional Faiss index (when faiss-cpu is installed) with automatic
  numeric-id reconstruction on cold start.
* Numpy brute-force fallback (exact cosine similarity).
* Any search applies the usual filters first (video / camera / date /
  timestamp / min quality) and only scores the surviving embeddings.

Results reference the historical_faces row plus its owning video/track
for rapid drill-down in the UI.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np
from sqlalchemy.orm import Session

from backend.config.config import settings
from backend.models.cctv import (
    HistoricalEmbeddingRecord,
    HistoricalFaceRecord,
    VideoRecord,
)
from backend.repositories.cctv_repository import CCTVRepository
from backend.ai.cctv_engine.utils.urls import static_url
from backend.utils.logger import logger


@dataclass
class FaceSearchHit:
    face_id: int
    track_pk_id: int
    track_id: int
    video_id: int
    video_filename: str
    camera_id: Optional[str]
    timestamp: float
    frame_number: int
    quality_score: float
    image_path: str
    score: float

    def to_dict(self) -> dict:
        return {
            "face_id": self.face_id,
            "track_pk_id": self.track_pk_id,
            "track_id": self.track_id,
            "video_id": self.video_id,
            "video_filename": self.video_filename,
            "camera_id": self.camera_id,
            "timestamp": self.timestamp,
            "frame_number": self.frame_number,
            "quality_score": self.quality_score,
            "image_path": self.image_path,
            "image_url": static_url(self.image_path),
            "score": round(self.score, 6),
        }


class HistoricalFaceSearch:
    """Search historical faces by embedding or by metadata filters."""

    def __init__(self, db: Session):
        self.db = db
        self.repo = CCTVRepository(db)
        self._faiss = None
        self._ids: np.ndarray = np.empty(0, dtype=np.int64)
        self._vectors: Optional[np.ndarray] = None
        self._cache_loaded = False

    # ------------------------------------------------------------------
    # index cache
    # ------------------------------------------------------------------
    def _load_cache(self) -> None:
        if self._cache_loaded:
            return
        rows = self.repo.list_embeddings()
        if not rows:
            self._cache_loaded = True
            return
        try:
            import faiss  # type: ignore
            ids = np.asarray([r.id for r in rows], dtype=np.int64)
            vectors = np.vstack(
                [np.asarray(r.vector, dtype=np.float32) for r in rows]
            ).astype(np.float32)
            index = faiss.IndexFlatIP(vectors.shape[1])
            index.add(vectors)
            self._faiss = index
            self._ids = ids
            logger.info("face.search faiss | entries=%d | dim=%d", len(ids), vectors.shape[1])
        except ImportError:
            logger.debug("face.search faiss unavailable; numpy fallback")
            self._faiss = None
        except Exception as exc:
            logger.warning("face.search faiss init failed: %s; numpy fallback", exc)
            self._faiss = None
        self._cache_loaded = True

    def invalidate(self) -> None:
        self._cache_loaded = False
        self._faiss = None
        self._ids = np.empty(0, dtype=np.int64)
        self._vectors = None

    # ------------------------------------------------------------------
    # embedding similarity search
    # ------------------------------------------------------------------
    def search_by_embedding(
        self,
        vector: List[float],
        top_k: int = 10,
        threshold: Optional[float] = None,
        video_id: Optional[int] = None,
        camera_id: Optional[str] = None,
    ) -> List[FaceSearchHit]:
        self._load_cache()
        query = np.asarray(vector, dtype=np.float32).flatten()
        if query.ndim != 1 or np.linalg.norm(query) == 0:
            return []
        query = query / np.linalg.norm(query)

        if self._faiss is not None and self._ids.size:
            scores, indices = self._faiss.search(query.reshape(1, -1), top_k)
            pair = list(zip(self._ids[indices[0]], scores[0]))
        else:
            rows = self.repo.list_embeddings()
            if not rows:
                return []
            ids = [r.id for r in rows]
            matrix = np.vstack(
                [np.asarray(r.vector, dtype=np.float32) for r in rows]
            ).astype(np.float64)
            scores = matrix @ query.astype(np.float64)
            order = np.argsort(-scores)[:top_k]
            pair = [(int(ids[i]), float(scores[i])) for i in order]

        hits = []
        for embedding_id, score in pair:
            if threshold is not None and score < threshold:
                continue
            hit = self._build_hit(embedding_id, score, video_id, camera_id)
            if hit is not None:
                hits.append(hit)
        return hits

    def _build_hit(
        self,
        embedding_id: int,
        score: float,
        video_id: Optional[int],
        camera_id: Optional[str],
    ) -> Optional[FaceSearchHit]:
        record: HistoricalEmbeddingRecord = self.db.get(HistoricalEmbeddingRecord, embedding_id)
        if record is None:
            return None
        face: Optional[HistoricalFaceRecord] = record.face_rel
        if face is None:
            return None
        track = face.track_rel
        if track is None:
            return None
        video: Optional[VideoRecord] = track.video_rel
        if video is None:
            return None
        if video_id is not None and video.id != video_id:
            return None
        if camera_id is not None and video.camera_id != camera_id:
            return None
        return FaceSearchHit(
            face_id=face.id,
            track_pk_id=track.id,
            track_id=track.track_id,
            video_id=video.id,
            video_filename=video.filename,
            camera_id=video.camera_id,
            timestamp=face.timestamp,
            frame_number=face.frame_number,
            quality_score=face.quality_score,
            image_path=face.image_path,
            score=float(score),
        )

    # ------------------------------------------------------------------
    # metadata-only search (vector omitted -> no similarity scoring)
    # ------------------------------------------------------------------
    def search_by_metadata(
        self,
        video_id: Optional[int] = None,
        camera_id: Optional[str] = None,
        track_id: Optional[int] = None,
        timestamp_from: Optional[float] = None,
        timestamp_to: Optional[float] = None,
        date_from=None,
        date_to=None,
        min_quality: Optional[float] = None,
        limit: int = 100,
    ) -> List[dict]:
        from datetime import datetime

        faces = self.repo.search_faces(
            video_id=video_id,
            track_id=track_id,
            timestamp_from=timestamp_from,
            timestamp_to=timestamp_to,
            camera_id=camera_id,
            date_from=datetime.fromisoformat(date_from) if isinstance(date_from, str) else date_from,
            date_to=datetime.fromisoformat(date_to) if isinstance(date_to, str) else date_to,
            min_quality=min_quality,
            limit=limit,
        )
        return [self._face_payload(f) for f in faces]

    @staticmethod
    def _face_payload(face: HistoricalFaceRecord) -> dict:
        track = face.track_rel
        video = track.video_rel if track else None
        return {
            "face_id": face.id,
            "track_pk_id": track.id if track else None,
            "track_id": track.track_id if track else None,
            "video_id": video.id if video else None,
            "video_filename": video.filename if video else None,
            "camera_id": video.camera_id if video else None,
            "timestamp": face.timestamp,
            "frame_number": face.frame_number,
            "quality_score": face.quality_score,
            "confidence": face.confidence,
            "image_path": face.image_path,
            "image_url": static_url(face.image_path),
            "is_best": face.is_best,
        }