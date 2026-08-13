"""Unit tests for the similarity engine (cosine / euclidean / thresholds)."""
import numpy as np
import pytest

from backend.ai.face_engine.constants import (
    SIMILARITY_METRIC_COSINE,
    SIMILARITY_METRIC_EUCLIDEAN,
)
from backend.ai.face_engine.models.schemas import vector_l2_norm
from backend.ai.face_engine.similarity.engine import SimilarityEngine
from backend.utils.exceptions import ValidationError


@pytest.fixture
def engine():
    return SimilarityEngine()


@pytest.fixture
def vectors():
    rng = np.random.RandomState(42)
    a = vector_l2_norm(rng.randn(512).astype(np.float32))
    b = vector_l2_norm(rng.randn(512).astype(np.float32))
    return a, b


class TestCosineSimilarity:
    def test_identical_vectors_score_one(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric=SIMILARITY_METRIC_COSINE)
        assert result.similarity_score == pytest.approx(1.0, abs=1e-6)
        assert result.is_match is True

    def test_different_vectors_low_score(self, engine, vectors):
        a, b = vectors
        result = engine.compare(a, b, metric=SIMILARITY_METRIC_COSINE)
        assert result.similarity_score < 0.5
        assert result.is_match is False

    def test_orthogonal_vectors_zero(self, engine):
        result = engine.compare([1, 0], [0, 1], metric=SIMILARITY_METRIC_COSINE)
        assert result.similarity_score == pytest.approx(0.0, abs=1e-6)

    def test_dimension_mismatch_rejected(self, engine):
        with pytest.raises(ValidationError):
            engine.compare([1, 0, 0], [1, 0])


class TestEuclidean:
    def test_identical_vectors_zero_distance(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric=SIMILARITY_METRIC_EUCLIDEAN)
        assert result.is_match is True
        assert result.similarity_score == pytest.approx(1.0, abs=1e-6)

    def test_different_vectors_not_match(self, engine, vectors):
        a, b = vectors
        result = engine.compare(a, b, metric=SIMILARITY_METRIC_EUCLIDEAN)
        assert result.is_match is False


class TestThresholds:
    def test_custom_cosine_threshold(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric="cosine", threshold=0.999)
        assert result.is_match is True
        assert result.threshold == 0.999

    def test_default_cosine_threshold(self, engine, vectors):
        a, b = vectors
        result = engine.compare(a, b, metric="cosine")
        assert result.threshold == 0.55

    def test_invalid_metric(self, engine, vectors):
        a, b = vectors
        with pytest.raises(ValidationError):
            engine.compare(a, b, metric="manhattan")

    def test_reject_negative_threshold(self, engine, vectors):
        a, b = vectors
        with pytest.raises(ValidationError):
            engine.compare(a, b, metric="cosine", threshold=-0.1)


class TestConfidence:
    def test_confidence_ranges(self, engine, vectors):
        a, b = vectors
        match = engine.compare(a, a, metric="cosine")
        assert 0.0 <= match.confidence <= 1.0
        non_match = engine.compare(a, b, metric="cosine")
        assert 0.0 <= non_match.confidence <= 1.0

    def test_clear_match_high_confidence(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric="cosine")
        assert result.confidence > 0.99

    def test_scores_are_python_floats(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric="cosine")
        assert isinstance(result.similarity_score, float)
        assert isinstance(result.confidence, float)


class TestDistance:
    def test_cosine_distance_is_one_minus_score(self, engine, vectors):
        a, b = vectors
        result = engine.compare(a, b, metric="cosine")
        assert result.distance == pytest.approx(1.0 - result.similarity_score, abs=1e-6)

    def test_identical_cosine_distance_zero(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric="cosine")
        assert result.distance == pytest.approx(0.0, abs=1e-6)

    def test_euclidean_distance_is_raw_norm(self, engine, vectors):
        a, b = vectors
        result = engine.compare(a, b, metric="euclidean")
        expected = float(np.linalg.norm(np.asarray(a, dtype=np.float64)
                                        - np.asarray(b, dtype=np.float64)))
        assert result.distance == pytest.approx(expected, abs=1e-6)

    def test_identical_euclidean_distance_zero(self, engine, vectors):
        a, _ = vectors
        result = engine.compare(a, a, metric="euclidean")
        assert result.distance == pytest.approx(0.0, abs=1e-6)

    def test_batch_includes_distance(self, engine):
        rng = np.random.RandomState(3)
        query = vector_l2_norm(rng.randn(16).astype(np.float32))
        candidates = np.vstack(
            [vector_l2_norm(rng.randn(16).astype(np.float32)) for _ in range(5)]
        )
        results = engine.compare_batch(query, candidates, metric="euclidean")
        for r in results:
            assert isinstance(r["distance"], float)
            assert r["distance"] >= 0.0


class TestBatch:
    def test_compare_batch_shape(self, engine):
        rng = np.random.RandomState(3)
        query = vector_l2_norm(rng.randn(16).astype(np.float32))
        candidates = np.vstack(
            [vector_l2_norm(rng.randn(16).astype(np.float32)) for _ in range(5)]
        )
        results = engine.compare_batch(query, candidates, metric="cosine")
        assert len(results) == 5
        for r in results:
            assert isinstance(r["similarity_score"], float)