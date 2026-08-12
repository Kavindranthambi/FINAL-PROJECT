"""Unit tests for EmbeddingRepository against an in-memory SQLite database."""
import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.ai.face_engine.models.schemas import vector_l2_norm
from backend.models.face_embedding import (
    EmbeddingMetadataRecord,
    FaceEmbeddingRecord,
)
from backend.repositories.embedding_repository import EmbeddingRepository
from backend.utils.exceptions import ValidationError
from tests.conftest import make_embedding


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    # Import ALL models so every FK dependency is registered before create_all
    from backend.models.user import User, Role, Permission, ActivityLog, RefreshToken
    from backend.models.criminal import Criminal, CriminalImage, CrimeCategory
    from backend.database.session import Base
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    engine.dispose()


def _embedding(dim=8):
    rng = np.random.RandomState(4)
    vector = vector_l2_norm(rng.randn(dim).astype(np.float32))
    from backend.ai.face_engine.models.schemas import FaceEmbedding
    return FaceEmbedding(vector=vector, model_name="test-arcface", dimension=dim)


def quality_metadata(**overrides):
    meta = {
        "quality_score": 88.5,
        "blur_score": 90.0,
        "brightness": 128.0,
        "sharpness": 42.0,
        "resolution": 112,
        "pose": {"yaw": 2.0, "pitch": -1.0, "roll": 0.5},
        "detection_confidence": 0.96,
        "detector_model": "retinaface-test",
        "is_occluded": False,
        "is_duplicate": False,
    }
    meta.update(overrides)
    return meta


class TestCreate:
    def test_create_with_metadata(self, db_session):
        repo = EmbeddingRepository(db_session)
        record = repo.create_embedding(
            criminal_id=1,
            embedding=_embedding(),
            quality_metadata=quality_metadata(),
        )
        assert record.id is not None
        assert record.criminal_id == 1
        assert record.model_name == "test-arcface"
        assert len(record.vector) == 8
        assert record.metadata_record.quality_score == pytest.approx(88.5)

    def test_create_many(self, db_session):
        repo = EmbeddingRepository(db_session)
        records = repo.create_many_embeddings(
            criminal_id=2,
            embeddings=[_embedding(), _embedding()],
            quality_metadata_list=[quality_metadata(), quality_metadata()],
        )
        assert len(records) == 2
        assert repo.count_all() == 2

    def test_vector_round_trip(self, db_session):
        repo = EmbeddingRepository(db_session)
        emb = _embedding()
        record = repo.create_embedding(criminal_id=1, embedding=emb)
        loaded = repo.get_embedding(record.id)
        np.testing.assert_allclose(loaded.vector, emb.vector_list, atol=1e-6)

    def test_assert_criminal_exists_validates(self, db_session):
        repo = EmbeddingRepository(db_session)
        with pytest.raises(ValidationError):
            repo.assert_criminal_exists(999)


class TestRead:
    def test_get_by_criminal(self, db_session):
        repo = EmbeddingRepository(db_session)
        repo.create_embedding(criminal_id=1, embedding=_embedding())
        repo.create_embedding(criminal_id=1, embedding=_embedding())
        repo.create_embedding(criminal_id=2, embedding=_embedding())
        assert len(repo.get_by_criminal(1)) == 2

    def test_get_all_entries(self, db_session):
        repo = EmbeddingRepository(db_session)
        repo.create_embedding(
            criminal_id=1, embedding=_embedding(), quality_metadata=quality_metadata()
        )
        entries = repo.get_all_entries()
        assert len(entries) == 1
        assert entries[0].criminal_id == 1
        assert entries[0].metadata["quality_score"] == pytest.approx(88.5)


class TestUpdateDelete:
    def test_update_vector(self, db_session):
        repo = EmbeddingRepository(db_session)
        record = repo.create_embedding(criminal_id=1, embedding=_embedding())
        new_emb = _embedding()
        updated = repo.update_embedding_vector(record.id, new_emb)
        np.testing.assert_allclose(updated.vector, new_emb.vector_list)

    def test_update_metadata(self, db_session):
        repo = EmbeddingRepository(db_session)
        record = repo.create_embedding(
            criminal_id=1, embedding=_embedding(), quality_metadata=quality_metadata()
        )
        repo.update_metadata(record.id, {"quality_score": 55.0})
        assert repo.get_embedding(record.id).metadata_record.quality_score == pytest.approx(55.0)

    def test_delete(self, db_session):
        repo = EmbeddingRepository(db_session)
        record = repo.create_embedding(criminal_id=1, embedding=_embedding())
        assert repo.delete_embedding(record.id) is True
        assert repo.delete_embedding(record.id) is False

    def test_delete_by_criminal(self, db_session):
        repo = EmbeddingRepository(db_session)
        repo.create_embedding(criminal_id=1, embedding=_embedding())
        repo.create_embedding(criminal_id=1, embedding=_embedding())
        assert repo.delete_by_criminal(1) == 2