"""
Unit tests for the chunked/resumable video upload manager + service layer.

Separate from test_cctv_engine.py because it exercises the upload
protocol (init -> chunk(s) -> complete / cancel) rather than the
AI pipeline.
"""
from __future__ import annotations

import io
import os

import pytest

from backend.ai.cctv_engine.upload.chunk_upload_manager import ChunkUploadManager
from backend.utils.exceptions import (
    FileTooLargeError,
    InvalidFileTypeError,
    NotFoundError,
    ValidationError,
    VideoAlreadyExistsError,
)


@pytest.fixture(autouse=True)
def _cleanup_sessions():
    """Reset the singleton between tests so upload_ids never collide."""
    manager = ChunkUploadManager.get_instance()
    for upload_id in list(manager._sessions):
        manager.cancel(upload_id)
    yield
    for upload_id in list(manager._sessions):
        manager.cancel(upload_id)


def _sample_bytes(total: int) -> bytes:
    return bytes((i * 31) % 251 for i in range(total))


# ======================================================================
# ChunkUploadManager
# ======================================================================
def test_init_returns_plan():
    plan = ChunkUploadManager.get_instance().init("cam.mp4", 100, chunk_size=30)
    assert plan["upload_id"]
    assert plan["chunk_size"] == 30
    assert plan["chunk_count"] == 4  # ceil(100 / 30)


def test_init_rejects_bad_extension():
    with pytest.raises(InvalidFileTypeError):
        ChunkUploadManager.get_instance().init("evil.exe", 100)


def test_init_rejects_oversized_file(monkeypatch):
    from backend.config.config import settings
    monkeypatch.setattr(settings, "CCTV_MAX_VIDEO_BYTES", 1000)
    with pytest.raises(FileTooLargeError):
        ChunkUploadManager.get_instance().init("cam.mp4", 1001)


def test_chunk_roundtrip_sequential():
    manager = ChunkUploadManager.get_instance()
    data = _sample_bytes(100)
    upload_id = manager.init("cam.mp4", 100, chunk_size=30)["upload_id"]

    progress = manager.upload_chunk(upload_id, 0, data[0:30])
    assert progress["received_bytes"] == 30
    manager.upload_chunk(upload_id, 1, data[30:60])
    manager.upload_chunk(upload_id, 2, data[60:90])
    progress = manager.upload_chunk(upload_id, 3, data[90:100])
    assert progress["received_chunks"] == 4
    assert progress["received_bytes"] == 100

    finalized = manager.complete(upload_id)
    assert finalized["file_size"] == 100
    assert len(finalized["sha256"]) == 64
    assert finalized["part_path"].endswith(".part")


def test_chunk_roundtrip_out_of_order():
    """The protocol tolerates chunks arriving in any order."""
    manager = ChunkUploadManager.get_instance()
    data = _sample_bytes(100)
    upload_id = manager.init("cam.mp4", 100, chunk_size=30)["upload_id"]

    manager.upload_chunk(upload_id, 3, data[90:100])
    manager.upload_chunk(upload_id, 1, data[30:60])
    manager.upload_chunk(upload_id, 0, data[0:30])
    manager.upload_chunk(upload_id, 2, data[60:90])

    finalized = manager.complete(upload_id)
    # reassembled file must be byte-identical to the original
    with open(finalized["part_path"], "rb") as fh:
        assert fh.read() == data


def test_chunk_duplicate_upload_is_idempotent():
    manager = ChunkUploadManager.get_instance()
    upload_id = manager.init("cam.mp4", 60, chunk_size=60)["upload_id"]
    manager.upload_chunk(upload_id, 0, _sample_bytes(60))
    progress = manager.upload_chunk(upload_id, 0, _sample_bytes(60))
    assert progress["received_chunks"] == 1
    assert progress["received_bytes"] == 60


def test_chunk_wrong_size_rejected():
    manager = ChunkUploadManager.get_instance()
    upload_id = manager.init("cam.mp4", 60, chunk_size=60)["upload_id"]
    with pytest.raises(ValidationError):
        manager.upload_chunk(upload_id, 0, b"short")


def test_chunk_index_out_of_range():
    manager = ChunkUploadManager.get_instance()
    upload_id = manager.init("cam.mp4", 60, chunk_size=60)["upload_id"]
    with pytest.raises(ValidationError):
        manager.upload_chunk(upload_id, 5, b"x" * 60)


def test_complete_missing_chunk_rejected():
    manager = ChunkUploadManager.get_instance()
    upload_id = manager.init("cam.mp4", 100, chunk_size=30)["upload_id"]
    manager.upload_chunk(upload_id, 0, _sample_bytes(30))
    with pytest.raises(ValidationError):
        manager.complete(upload_id)


def test_cancel_removes_session_and_part_file():
    manager = ChunkUploadManager.get_instance()
    upload_id = manager.init("cam.mp4", 60, chunk_size=60)["upload_id"]
    manager.upload_chunk(upload_id, 0, _sample_bytes(60))
    assert manager.cancel(upload_id) is True
    with pytest.raises(NotFoundError):
        manager.status(upload_id)
    assert manager.cancel(upload_id) is False


def test_expired_session_rejected(monkeypatch):
    manager = ChunkUploadManager.get_instance()
    upload_id = manager.init("cam.mp4", 60, chunk_size=60)["upload_id"]
    session = manager._sessions[upload_id]
    session.created_at = 0  # force expiry
    with pytest.raises(NotFoundError):
        manager.status(upload_id)


def test_unknown_upload_id_not_found():
    with pytest.raises(NotFoundError):
        ChunkUploadManager.get_instance().status("deadbeef")


# ======================================================================
# CCTVService integration (dup detection + finalize reuse)
# ======================================================================
def _make_service(tmp_path, monkeypatch):
    """CCTVService bound to a throw-away in-memory DB (isolated from the
    main application database used by other tests)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.config.config import settings
    monkeypatch.setattr(settings, "CCTV_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "CCTV_OUTPUT_DIR", str(tmp_path / "output"))

    engine = create_engine("sqlite://")
    from backend.database.session import Base
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    from backend.services.cctv_service import CCTVService
    service = CCTVService(session)
    return service


def test_service_chunk_upload_dedup_reports_existing(tmp_path, monkeypatch, sample_video_file):
    from backend.repositories.cctv_repository import CCTVRepository

    service = _make_service(tmp_path, monkeypatch)
    try:
        # upload the same video twice through the chunk protocol
        result_a = _chunk_upload(service, sample_video_file)
        assert result_a["video_id"] > 0
        with pytest.raises(VideoAlreadyExistsError):
            _chunk_upload(service, sample_video_file)
        assert CCTVRepository(service.db).get_video(result_a["video_id"]) is not None
    finally:
        service.db.close()


def _chunk_upload(service, path, chunk_size: int = 64 * 1024):
    size = os.path.getsize(path)
    plan = service.init_chunk_upload(os.path.basename(path), size, auto_start=False)
    upload_id = plan["upload_id"]
    with open(path, "rb") as fh:
        index = 0
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            service.upload_chunk(upload_id, index, chunk)
            index += 1
    return service.complete_chunk_upload(upload_id, auto_start=False)


@pytest.fixture(scope="session")
def sample_video_file():
    """Small but valid mp4 generated with OpenCV (reused by service tests)."""
    import cv2
    import numpy as np

    path = os.path.join(os.environ.get("TEMP", "/tmp"), "cctv_chunk_upload.mp4")
    if not os.path.exists(path):
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (360, 360))
        assert writer.isOpened()
        for i in range(10):
            frame = np.zeros((360, 360, 3), dtype=np.uint8)
            cv2.rectangle(frame, (40 + i * 6, 90), (90 + i * 6, 160), (255, 255, 255), -1)
            writer.write(frame)
        writer.release()
    return path