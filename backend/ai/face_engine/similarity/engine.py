"""
Similarity engine.

Computes pairwise face similarity with two supported metrics:

* Cosine similarity (0..1, higher = more similar) - the ArcFace-native
  metric since embeddings are L2-normalized.
* Euclidean distance (lower = more similar).

Thresholds are configurable per call and are normalized to a 0..1
*score* in both metrics so callers always see a consistent
"similarity_score" semantic. A confidence (0..1) is derived from how
far the score sits from the decision threshold.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from backend.ai.face_engine.constants import (
    DEFAULT_COSINE_THRESHOLD,
    DEFAULT_EUCLIDEAN_THRESHOLD,
    SIMILARITY_METRIC_COSINE,
    SIMILARITY_METRIC_EUCLIDEAN,
)
from backend.ai.face_engine.models.schemas import ComparisonResult
from backend.utils.exceptions import ValidationError


class SimilarityEngine:
    """Pure-python/numpy metric engine - no AI models required."""

    # ------------------------------------------------------------------
    # Metric primitives
    # ------------------------------------------------------------------
    @staticmethod
    def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        va = np.asarray(a, dtype=np.float64).flatten()
        vb = np.asarray(b, dtype=np.float64).flatten()
        if va.shape != vb.shape:
            raise ValidationError(f"Embedding dimension mismatch: {va.shape} vs {vb.shape}")
        norm_a = float(np.linalg.norm(va))
        norm_b = float(np.linalg.norm(vb))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return float(np.dot(va, vb) / (norm_a * norm_b))

    @staticmethod
    def euclidean_distance(a: np.ndarray, b: np.ndarray) -> float:
        va = np.asarray(a, dtype=np.float64).flatten()
        vb = np.asarray(b, dtype=np.float64).flatten()
        if va.shape != vb.shape:
            raise ValidationError(f"Embedding dimension mismatch: {va.shape} vs {vb.shape}")
        return float(np.linalg.norm(va - vb))

    # ------------------------------------------------------------------
    # Unified comparison API
    # ------------------------------------------------------------------
    def compare(
        self,
        embedding_a: np.ndarray,
        embedding_b: np.ndarray,
        metric: str = SIMILARITY_METRIC_COSINE,
        threshold: Optional[float] = None,
    ) -> ComparisonResult:
        """
        Compare two embeddings.

        Args:
            embedding_a: first embedding vector.
            embedding_b: second embedding vector.
            metric: SIMILARITY_METRIC_COSINE or SIMILARITY_METRIC_EUCLIDEAN.
            threshold: match threshold. Defaults to metric-specific constant.

        Returns:
            :class:`ComparisonResult` with score (0..1), confidence, and is_match.
        """
        metric, threshold = self._normalize(metric, threshold)
        raw = (
            self.cosine_similarity(embedding_a, embedding_b)
            if metric == SIMILARITY_METRIC_COSINE
            else self.euclidean_distance(embedding_a, embedding_b)
        )
        score, is_match, confidence = self._finalize(raw, metric, threshold)
        distance = float(1.0 - score) if metric == SIMILARITY_METRIC_COSINE else float(raw)

        return ComparisonResult(
            similarity_score=round(score, 6),
            confidence=round(confidence, 6),
            metric=metric,
            threshold=threshold,
            is_match=bool(is_match),
            distance=round(distance, 6),
        )

    # ------------------------------------------------------------------
    # Batch helpers
    # ------------------------------------------------------------------
    def compare_batch(
        self,
        query: np.ndarray,
        candidates: np.ndarray,
        metric: str = SIMILARITY_METRIC_COSINE,
        threshold: Optional[float] = None,
    ) -> list:
        """Compare a query embedding against many candidates (vectorized)."""
        metric, threshold = self._normalize(metric, threshold)
        q = np.asarray(query, dtype=np.float64).flatten()
        cand = np.asarray(candidates, dtype=np.float64).reshape(-1, q.shape[0])

        if metric == SIMILARITY_METRIC_COSINE:
            qn = q / max(float(np.linalg.norm(q)), 1e-12)
            cn = cand / np.maximum(np.linalg.norm(cand, axis=1, keepdims=True), 1e-12)
            raw = cn @ qn
            is_match = raw >= threshold
            confidence = self._confidence_from_score(raw, is_match)
            return [
                {
                    "raw_score": round(float(raw[i]), 6),
                    "similarity_score": round(float(raw[i]), 6),
                    "distance": round(float(1.0 - raw[i]), 6),
                    "is_match": bool(is_match[i]),
                    "confidence": round(float(confidence[i]), 6),
                    "metric": metric,
                    "threshold": threshold,
                }
                for i in range(raw.shape[0])
            ]

        diffs = cand - q
        raw = np.linalg.norm(diffs, axis=1)
        is_match = raw <= threshold
        confidence = self._confidence_from_score(raw, is_match, inverted=True)
        return [
            {
                "raw_score": round(float(raw[i]), 6),
                "similarity_score": round(self._invert(raw[i]), 6),
                "distance": round(float(raw[i]), 6),
                "is_match": bool(is_match[i]),
                "confidence": round(float(confidence[i]), 6),
                "metric": metric,
                "threshold": threshold,
            }
            for i in range(raw.shape[0])
        ]

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize(metric: str, threshold: Optional[float]):
        metric = (metric or SIMILARITY_METRIC_COSINE).strip().lower()
        if metric not in (SIMILARITY_METRIC_COSINE, SIMILARITY_METRIC_EUCLIDEAN):
            raise ValidationError(
                f"Unsupported similarity metric '{metric}'. "
                f"Use '{SIMILARITY_METRIC_COSINE}' or '{SIMILARITY_METRIC_EUCLIDEAN}'."
            )
        if threshold is None:
            threshold = (
                DEFAULT_COSINE_THRESHOLD
                if metric == SIMILARITY_METRIC_COSINE
                else DEFAULT_EUCLIDEAN_THRESHOLD
            )
        threshold = float(threshold)
        if threshold < 0:
            raise ValidationError("Similarity threshold must be non-negative")
        return metric, threshold

    def _finalize(self, raw: float, metric: str, threshold: float):
        """Convert raw metric value to (score, is_match, confidence)."""
        if metric == SIMILARITY_METRIC_COSINE:
            score = float(np.clip(raw, -1.0, 1.0))
            is_match = score >= threshold
            if is_match:
                confidence = 0.5 + 0.5 * (score - threshold) / max(1.0 - threshold, 1e-6)
            else:
                confidence = 0.5 - 0.5 * (threshold - score) / max(threshold, 1e-6)
        else:
            score = self._invert(raw)
            thr_norm = self._invert(threshold)
            is_match = raw <= threshold
            if is_match:
                confidence = 0.5 + 0.5 * (thr_norm - score) / max(thr_norm, 1e-6)
            else:
                confidence = 0.5 - 0.5 * (score - thr_norm) / max(1.0 - thr_norm, 1e-6)
        return score, is_match, float(np.clip(confidence, 0.0, 1.0))

    @staticmethod
    def _invert(raw: float) -> float:
        """Map euclidean distance to a 0..1 similarity score."""
        return float(np.clip(1.0 / (1.0 + raw), 0.0, 1.0))

    @staticmethod
    def _confidence_from_score(
        raw: np.ndarray, is_match: np.ndarray, inverted: bool = False
    ) -> np.ndarray:
        """Vectorized confidence (margin between score and its space center)."""
        margin = np.abs(np.where(inverted, 1.0 / (1.0 + raw) - 0.5, raw - 0.5))
        confidence = np.where(
            is_match,
            0.5 + np.clip(margin, 0.0, 0.5),
            0.5 - np.clip(margin, 0.0, 0.5),
        )
        return np.clip(confidence, 0.0, 1.0)
