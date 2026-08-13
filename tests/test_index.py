"""Unit tests for the in-memory nearest-neighbour face index."""
import numpy as np
import pytest

from backend.ai.face_engine.index.vector_index import FaceIndex
from backend.ai.face_engine.models.schemas import FaceIndexEntry, vector_l2_norm
from backend.utils.exceptions import ValidationError


def _entry(entry_id: int, criminal_id: int, seed: int, dim: int = 16) -> FaceIndexEntry:
    rng = np.random.RandomState(seed)
    return FaceIndexEntry(
        id=entry_id,
        criminal_id=criminal_id,
        image_id=None,
        vector=vector_l2_norm(rng.randn(dim).astype(np.float32)),
        model_name="test-arcface",
        metadata={"quality_score": 90.0},
    )


@pytest.fixture
def index():
    return FaceIndex(similarity_engine=None, capacity=100)


class TestMutations:
    def test_insert_and_size(self, index):
        index.insert(_entry(1, 1, seed=1))
        index.insert(_entry(2, 2, seed=2))
        assert index.size == 2

    def test_duplicate_insert_rejected(self, index):
        index.insert(_entry(1, 1, seed=1))
        with pytest.raises(ValidationError):
            index.insert(_entry(1, 1, seed=1))

    def test_delete(self, index):
        index.insert(_entry(1, 1, seed=1))
        index.insert(_entry(2, 2, seed=2))
        assert index.delete(1) is True
        assert index.size == 1
        assert index.delete(99) is False

    def test_update(self, index):
        index.insert(_entry(1, 1, seed=1))
        updated = _entry(1, 5, seed=3)
        assert index.update(updated) is True
        assert index.get_entry(1).criminal_id == 5
        assert index.update(_entry(99, 1, seed=1)) is False

    def test_clear_and_rebuild(self, index):
        index.insert(_entry(1, 1, seed=1))
        index.clear()
        assert index.size == 0
        index.rebuild([_entry(2, 2, seed=2), _entry(3, 3, seed=3)])
        assert index.size == 2


class TestSearch:
    def _populated(self):
        idx = FaceIndex(capacity=100)
        entries = [
            _entry(1, 1, seed=10),
            _entry(2, 2, seed=20),
            _entry(3, 3, seed=30),
            _entry(4, 4, seed=40),
        ]
        idx.rebuild(entries)
        return idx, entries

    def test_top_k_ranking(self):
        idx, entries = self._populated()
        result = idx.search(entries[0].vector, top_k=2)
        assert len(result.hits) == 2
        # Nearest hit to entry 0 is itself
        assert result.hits[0].id == entries[0].id
        assert result.hits[0].score == pytest.approx(1.0, abs=1e-6)

    def test_exclude_ids(self):
        idx, entries = self._populated()
        result = idx.search(entries[0].vector, top_k=3, exclude_ids=[entries[0].id])
        assert result.hits[0].id != entries[0].id

    def test_empty_index(self):
        result = FaceIndex().search(np.zeros(16, dtype=np.float32), top_k=5)
        assert result.hits == []
        assert result.total_scanned == 0

    def test_dimension_mismatch_rejected(self):
        idx, entries = self._populated()
        with pytest.raises(ValidationError):
            idx.search(np.zeros(32, dtype=np.float32))

    def test_invalid_metric_rejected(self):
        idx, entries = self._populated()
        with pytest.raises(ValidationError):
            idx.search(entries[0].vector, metric="manhattan")

    def test_metadata_preserved(self):
        idx, entries = self._populated()
        result = idx.search(entries[0].vector, top_k=1)
        assert result.hits[0].metadata["quality_score"] == 90.0

    def test_euclidean_metric(self):
        idx, entries = self._populated()
        result = idx.search(entries[0].vector, top_k=2, metric="euclidean")
        assert result.hits[0].id == entries[0].id

    def test_cosine_hit_includes_distance(self):
        idx, entries = self._populated()
        result = idx.search(entries[0].vector, top_k=2)
        assert result.hits[0].id == entries[0].id
        assert result.hits[0].distance == pytest.approx(0.0, abs=1e-6)
        for hit in result.hits:
            assert hit.distance == pytest.approx(1.0 - hit.score, abs=1e-6)

    def test_euclidean_hit_distance_is_raw_norm(self):
        idx, entries = self._populated()
        result = idx.search(entries[0].vector, top_k=2, metric="euclidean")
        assert result.hits[0].distance == pytest.approx(0.0, abs=1e-6)
        assert result.hits[0].distance >= 0.0