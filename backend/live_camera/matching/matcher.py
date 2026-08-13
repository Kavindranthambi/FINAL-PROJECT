"""
Live face matcher.

Searches the query embedding against two authorized reference sources:

1. criminal    - face_embeddings enrolled from the Criminal Database
2. historical  - historical_embeddings from processed CCTV recordings

Reference vectors are cached in-memory with a TTL and refreshed from the
database, so matches always reflect the latest enrollments without
re-loading on every frame.

Results are candidate matches only - the confidence band is derived from
configurable thresholds and never treated as identity proof.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from backend.config.config import settings
from backend.database.session import SessionLocal
from backend.utils.logger import logger


@dataclass
class MatchCandidate:
    """One candidate match against a reference embedding."""
    ref_id: int                 # face_embeddings.id / historical_embeddings.id
    matched_person_id: Optional[int]
    matched_name: Optional[str]
    matched_source: str         # criminal | historical
    similarity_score: float
    distance: float
    confidence_band: str

    def to_dict(self) -> dict:
        return {
            "ref_id": self.ref_id,
            "matched_person_id": self.matched_person_id,
            "matched_name": self.matched_name,
            "matched_source": self.matched_source,
            "similarity_score": round(self.similarity_score, 4),
            "distance": round(self.distance, 4),
            "confidence_band": self.confidence_band,
        }


@dataclass
class SearchOutcome:
    """Full search result for one live face."""
    query_vector: List[float] = field(default_factory=list)
    top_k: int = 0
    candidates: List[MatchCandidate] = field(default_factory=list)
    scanned: dict = field(default_factory=dict)
    searched_at: float = 0.0

    @property
    def best(self) -> Optional[MatchCandidate]:
        return self.candidates[0] if self.candidates else None


class LiveMatcher:
    """Cached top-K cosine search over criminal + historical embeddings."""

    def __init__(self, ttl: float = None):
        self.ttl = ttl if ttl is not None else settings.LIVE_EMBEDDING_CACHE_TTL
        self._criminal_cache: Optional[dict] = None
        self._criminal_ts = 0.0
        self._historical_cache: Optional[dict] = None
        self._historical_ts = 0.0

    # ------------------------------------------------------------------
    def _criminal_index(self) -> dict:
        now = time.time()
        if self._criminal_cache is None or now - self._criminal_ts > self.ttl:
            self._criminal_cache = self._load_criminal_vectors()
            self._criminal_ts = now
        return self._criminal_cache

    def _historical_index(self) -> dict:
        now = time.time()
        if self._historical_cache is None or now - self._historical_ts > self.ttl:
            self._historical_cache = self._load_historical_vectors()
            self._historical_ts = now
        return self._historical_cache

    # ------------------------------------------------------------------
    @staticmethod
    def _load_criminal_vectors() -> dict:
        from backend.models.criminal import Criminal
        from backend.models.face_embedding import FaceEmbeddingRecord

        session = SessionLocal()
        try:
            rows = (
                session.query(FaceEmbeddingRecord, Criminal)
                .join(Criminal, Criminal.id == FaceEmbeddingRecord.criminal_id)
                .all()
            )
        finally:
            session.close()

        vectors = []
        ids = []
        persons = []
        names = []
        for emb, criminal in rows:
            vec = emb.vector
            if not vec or len(vec) == 0:
                continue
            vectors.append(np.asarray(vec, dtype=np.float32))
            ids.append(emb.id)
            persons.append(criminal.id)
            names.append(f"{criminal.first_name} {criminal.last_name}".strip())
        if not vectors:
            return {"matrix": np.zeros((0, settings.AI_EMBEDDING_DIM), dtype=np.float32),
                    "ids": [], "persons": [], "names": []}
        matrix = np.stack(vectors)
        norm = np.linalg.norm(matrix, axis=1, keepdims=True)
        matrix = matrix / np.maximum(norm, 1e-9)
        return {"matrix": matrix, "ids": ids, "persons": persons, "names": names}

    @staticmethod
    def _load_historical_vectors() -> dict:
        from backend.models.cctv import (
            HistoricalEmbeddingRecord,
            HistoricalFaceRecord,
            TrackedPersonRecord,
            VideoRecord,
        )

        session = SessionLocal()
        try:
            rows = (
                session.query(
                    HistoricalEmbeddingRecord,
                    HistoricalFaceRecord,
                    TrackedPersonRecord,
                    VideoRecord,
                )
                .join(HistoricalFaceRecord,
                      HistoricalFaceRecord.id == HistoricalEmbeddingRecord.face_id)
                .join(TrackedPersonRecord,
                      TrackedPersonRecord.id == HistoricalFaceRecord.track_id)
                .join(VideoRecord, VideoRecord.id == TrackedPersonRecord.video_id)
                .all()
            )
        finally:
            session.close()

        vectors = []
        ids = []
        names = []
        for emb, face, track, video in rows:
            vec = emb.vector
            if not vec:
                continue
            vectors.append(np.asarray(vec, dtype=np.float32))
            ids.append(emb.id)
            names.append(
                f"historical:{video.filename or video.original_name or 'cctv'}"
                f":track{track.track_id}"
            )
        if not vectors:
            return {"matrix": np.zeros((0, settings.AI_EMBEDDING_DIM), dtype=np.float32),
                    "ids": [], "names": []}
        matrix = np.stack(vectors)
        norm = np.linalg.norm(matrix, axis=1, keepdims=True)
        matrix = matrix / np.maximum(norm, 1e-9)
        return {"matrix": matrix, "ids": ids, "names": names}

    # ------------------------------------------------------------------
    def confidence_band(self, score: float) -> str:
        if score >= settings.LIVE_BAND_HIGH:
            return "HIGH_CONFIDENCE"
        if score >= settings.LIVE_BAND_MEDIUM:
            return "MEDIUM_CONFIDENCE"
        if score >= settings.LIVE_MIN_MATCH:
            return "LOW_CONFIDENCE"
        return "NO_MATCH"

    def search(
        self,
        embedding_vector: np.ndarray,
        top_k: int = 5,
        include_historical: bool = True,
        min_score: float = None,
    ) -> SearchOutcome:
        """Rank candidates from the authorized databases."""
        min_score = min_score if min_score is not None else settings.LIVE_MIN_MATCH
        query = np.asarray(embedding_vector, dtype=np.float32).flatten()
        norm = float(np.linalg.norm(query))
        if norm == 0.0:
            return SearchOutcome(query_vector=query.tolist(), top_k=top_k,
                                 searched_at=time.time())
        query = query / norm

        outcome = SearchOutcome(
            query_vector=query.tolist(), top_k=top_k, searched_at=time.time()
        )
        candidates: List[MatchCandidate] = []
        scanned = {}

        criminal = self._criminal_index()
        scores = criminal["matrix"] @ query
        scanned["criminal"] = len(criminal["ids"])
        for idx in self._top_k_indices(scores, top_k * 2):
            score = float(scores[idx])
            if score < min_score:
                continue
            candidates.append(MatchCandidate(
                ref_id=criminal["ids"][idx],
                matched_person_id=criminal["persons"][idx],
                matched_name=criminal["names"][idx],
                matched_source="criminal",
                similarity_score=score,
                distance=round(1.0 - score, 6),
                confidence_band=self.confidence_band(score),
            ))

        if include_historical:
            historical = self._historical_index()
            scores_h = historical["matrix"] @ query
            scanned["historical"] = len(historical["ids"])
            for idx in self._top_k_indices(scores_h, top_k * 2):
                score = float(scores_h[idx])
                if score < min_score:
                    continue
                candidates.append(MatchCandidate(
                    ref_id=historical["ids"][idx],
                    matched_person_id=None,
                    matched_name=historical["names"][idx],
                    matched_source="historical",
                    similarity_score=score,
                    distance=round(1.0 - score, 6),
                    confidence_band=self.confidence_band(score),
                ))

        candidates.sort(key=lambda c: c.similarity_score, reverse=True)
        outcome.candidates = candidates[:top_k]
        outcome.scanned = scanned
        return outcome

    @staticmethod
    def _top_k_indices(scores: np.ndarray, k: int) -> List[int]:
        if scores.size == 0:
            return []
        k = min(k, scores.size)
        if k >= scores.size:
            return list(np.argsort(scores)[::-1][:k])
        return list(np.argpartition(-scores, k - 1)[:k].tolist())