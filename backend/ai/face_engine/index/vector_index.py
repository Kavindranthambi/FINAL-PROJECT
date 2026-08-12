"""
In-memory nearest-neighbour face index.

Backed by a NumPy matrix for cache-friendly vectorized scoring, with a
strict 1:1 mapping to the `face_embeddings` table via the repository.
The index supports:

* insert / delete / update   - incremental mutations
* search (top-K)             - vectorized cosine / euclidean scoring
* rebuild                    - full reload from the database

The index is NOT a replacement for PostgreSQL persistence; it is a
read-optimized projection that keeps top-K search fast without ANN
libraries, and remains correct up to AI_INDEX_CACHE_SIZE entries.
"""
from __future__ import annotations

import threading
from typing import List, Optional

import numpy as np

from backend.ai.face_engine.constants import (
    DEFAULT_COSINE_THRESHOLD,
    DEFAULT_EUCLIDEAN_THRESHOLD,
    SIMILARITY_METRIC_COSINE,
    SIMILARITY_METRIC_EUCLIDEAN,
)
from backend.ai.face_engine.models.schemas import (
    FaceIndexEntry,
    SearchHit,
    SearchResult,
)
from backend.ai.face_engine.similarity.engine import SimilarityEngine
from backend.config.config import settings
from backend.utils.exceptions import ValidationError
from backend.utils.logger import logger


class FaceIndex:
    """Thread-safe in-memory embedding index with top-K search."""

    def __init__(
        self,
        similarity_engine: Optional[SimilarityEngine] = None,
        capacity: Optional[int] = None,
    ) -> None:
        self._similarity = similarity_engine or SimilarityEngine()
        self._capacity = capacity or settings.AI_INDEX_CACHE_SIZE
        self._lock = threading.RLock()
        self._entries: List[FaceIndexEntry] = []
        self._matrix: Optional[np.ndarray] = None  # (N, D) float32

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------
    @property
    def size(self) -> int:
        with self._lock:
            return len(self._entries)

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def is_full(self) -> bool:
        return self.size >= self._capacity

    def get_entry(self, entry_id: int) -> Optional[FaceIndexEntry]:
        with self._lock:
            for entry in self._entries:
                if entry.id == entry_id:
                    return entry
        return None

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------
    def insert(self, entry: FaceIndexEntry) -> FaceIndexEntry:
        with self._lock:
            if any(e.id == entry.id for e in self._entries):
                raise ValidationError(f"Index entry with id={entry.id} already exists")
            if self.is_full:
                logger.warning("Face index full (%d); evicting nothing - search may degrade", self._capacity)
            self._entries.append(entry)
            self._rebuild_matrix_locked()
            logger.debug("Index insert id=%d | total=%d", entry.id, self.size)
            return entry

    def delete(self, entry_id: int) -> bool:
        with self._lock:
            before = len(self._entries)
            self._entries = [e for e in self._entries if e.id != entry_id]
            removed = len(self._entries) != before
            if removed:
                self._rebuild_matrix_locked()
                logger.debug("Index delete id=%d | total=%d", entry_id, self.size)
            return removed

    def update(self, entry: FaceIndexEntry) -> bool:
        with self._lock:
            for i, existing in enumerate(self._entries):
                if existing.id == entry.id:
                    self._entries[i] = entry
                    self._rebuild_matrix_locked()
                    logger.debug("Index update id=%d | total=%d", entry.id, self.size)
                    return True
        return False

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._matrix = None

    def rebuild(self, entries: List[FaceIndexEntry]) -> None:
        """Replace the whole index (used after a DB reload)."""
        with self._lock:
            self._entries = list(entries)
            self._rebuild_matrix_locked()
            logger.info("Face index rebuilt | total=%d | capacity=%d", self.size, self._capacity)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 5,
        metric: str = SIMILARITY_METRIC_COSINE,
        threshold: Optional[float] = None,
        exclude_ids: Optional[List[int]] = None,
    ) -> SearchResult:
        """
        Return the top-K most similar entries to *query_vector*.

        Args:
            query_vector: normalized embedding (512-d).
            top_k: number of hits to return (>= 1).
            metric: cosine or euclidean.
            threshold: match threshold (defaults to metric constant).
            exclude_ids: entries to skip (e.g. the query's own record).

        Returns:
            :class:`SearchResult` with hits sorted by similarity descending.
        """
        metric, threshold = self._normalize_metric_threshold(metric, threshold)
        top_k = max(1, int(top_k))

        with self._lock:
            total = self.size
            if total == 0 or self._matrix is None:
                return SearchResult(
                    query_id=None, metric=metric, threshold=threshold,
                    total_scanned=0, hits=[],
                )
            q = np.asarray(query_vector, dtype=np.float64).flatten()
            if q.shape[0] != self._matrix.shape[1]:
                raise ValidationError(
                    f"Query dimension {q.shape[0]} does not match index dimension {self._matrix.shape[1]}"
                )
            exclude = set(exclude_ids or [])

            if metric == SIMILARITY_METRIC_COSINE:
                qn = q / max(float(np.linalg.norm(q)), 1e-12)
                raw = self._matrix.astype(np.float64) @ qn
                order = np.argsort(-raw)
            else:
                diffs = self._matrix.astype(np.float64) - q
                raw = np.linalg.norm(diffs, axis=1)
                order = np.argsort(raw)

            hits: List[SearchHit] = []
            scanned = 0
            for idx in order:
                entry = self._entries[idx]
                if entry.id in exclude:
                    continue
                scanned += 1
                raw_score = float(raw[idx])
                if metric == SIMILARITY_METRIC_COSINE:
                    score = float(np.clip(raw_score, -1.0, 1.0))
                    is_match = score >= threshold
                else:
                    score = SimilarityEngine._invert(raw_score)
                    is_match = raw_score <= threshold
                hits.append(
                    SearchHit(
                        id=entry.id,
                        criminal_id=entry.criminal_id,
                        image_id=entry.image_id,
                        score=round(score, 6),
                        distance=round(
                            float(1.0 - score) if metric == SIMILARITY_METRIC_COSINE else raw_score,
                            6,
                        ),
                        is_match=is_match,
                        metadata=entry.metadata,
                    )
                )
                if len(hits) >= top_k:
                    break

            return SearchResult(
                query_id=None,
                metric=metric,
                threshold=threshold,
                total_scanned=total,
                hits=hits,
            )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize_metric_threshold(metric: str, threshold: Optional[float]):
        metric = (metric or SIMILARITY_METRIC_COSINE).strip().lower()
        if metric not in (SIMILARITY_METRIC_COSINE, SIMILARITY_METRIC_EUCLIDEAN):
            raise ValidationError(
                f"Unsupported similarity metric '{metric}'. Use '{SIMILARITY_METRIC_COSINE}' or "
                f"'{SIMILARITY_METRIC_EUCLIDEAN}'."
            )
        if threshold is None:
            threshold = (
                DEFAULT_COSINE_THRESHOLD
                if metric == SIMILARITY_METRIC_COSINE
                else DEFAULT_EUCLIDEAN_THRESHOLD
            )
        return metric, float(threshold)

    def _rebuild_matrix_locked(self) -> None:
        if not self._entries:
            self._matrix = None
            return
        self._matrix = np.asarray(
            [e.vector for e in self._entries], dtype=np.float32
        ).reshape(len(self._entries), -1)
