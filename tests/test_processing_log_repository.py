"""Unit tests for ProcessingLogRepository against an in-memory SQLite database."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    from backend.models.user import User, Role, Permission, ActivityLog, RefreshToken
    from backend.models.criminal import Criminal, CriminalImage, CrimeCategory
    from backend.models.face_embedding import EmbeddingMetadataRecord, FaceEmbeddingRecord
    from backend.models.processing_log import ProcessingLogRecord
    from backend.database.session import Base
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()
    engine.dispose()


class TestProcessingLogRepository:
    def test_create_log(self, db_session):
        from backend.repositories.processing_log_repository import ProcessingLogRepository
        repo = ProcessingLogRepository(db_session)
        record = repo.create_log(
            endpoint="detect",
            latency_ms=123.45,
            image_size=(640, 480),
            face_count=2,
            quality_score=88.5,
            detector_model="det_10g",
            recognition_model="w600k_r50",
            device="cpu",
        )
        assert record.id is not None
        assert record.endpoint == "detect"
        assert record.latency_ms == pytest.approx(123.45)
        assert record.image_width == 640
        assert record.face_count == 2
        assert record.detector_model == "det_10g"

    def test_create_log_with_entity_ids(self, db_session):
        from backend.repositories.processing_log_repository import ProcessingLogRepository
        repo = ProcessingLogRepository(db_session)
        record = repo.create_log(
            endpoint="index", latency_ms=50.0,
            criminal_id=7, image_id=3,
        )
        assert record.criminal_id == 7
        assert record.image_id == 3

    def test_list_and_count_filtered(self, db_session):
        from backend.repositories.processing_log_repository import ProcessingLogRepository
        repo = ProcessingLogRepository(db_session)
        repo.create_log(endpoint="detect", latency_ms=1.0)
        repo.create_log(endpoint="detect", latency_ms=2.0)
        repo.create_log(endpoint="search", latency_ms=3.0)

        assert repo.count_logs() == 3
        assert repo.count_logs(endpoint="detect") == 2
        logs = repo.list_logs(endpoint="detect", limit=10)
        assert len(logs) == 2
        assert all(log.endpoint == "detect" for log in logs)

    def test_to_dict_serializable(self, db_session):
        from backend.repositories.processing_log_repository import ProcessingLogRepository
        repo = ProcessingLogRepository(db_session)
        record = repo.create_log(endpoint="quality", latency_ms=9.9, face_count=1)
        payload = record.to_dict()
        assert payload["endpoint"] == "quality"
        assert payload["face_count"] == 1
        assert isinstance(payload["latency_ms"], float)
        assert payload["created_at"] is not None
