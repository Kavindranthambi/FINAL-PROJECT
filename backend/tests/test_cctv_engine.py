"""
Unit tests for the Historical CCTV Analytics Engine (Sprint 4).

Covers: metadata probe, smart sampler, ByteTrack tracking, the full
pipeline (with a stub face service over a generated test video), the
repository, and historical face similarity search.
"""
from __future__ import annotations

import os
import tempfile

import numpy as np
import pytest

from backend.ai.cctv_engine.probe.video_probe import probe_video
from backend.ai.cctv_engine.sampling.smart_sampler import (
    SampleFrame,
    SmartFrameSampler,
)
from backend.ai.cctv_engine.tracking.bytetrack import (
    ByteTrackTracker,
    STrack,
    iou_xyxy,
)


# ======================================================================
# Fixtures
# ======================================================================
@pytest.fixture(scope="module")
def sample_video_path():
    """Generate a 3-second 320x240 video with a moving bright square."""
    import cv2
    path = os.path.join(tempfile.gettempdir(), "cctv_test_engine.mp4")
    if os.path.exists(path):
        return path
    writer = cv2.VideoWriter(
        path, cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240)
    )
    assert writer.isOpened(), "VideoWriter could not open"
    for i in range(30):  # 3s @ 10fps
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        x = int(40 + i * 8)
        cv2.rectangle(frame, (x, 90), (x + 50, 160), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()
    return path


# ======================================================================
# Probe
# ======================================================================
def test_probe_video_metadata(sample_video_path):
    metadata = probe_video(sample_video_path)
    assert metadata.is_readable()
    assert metadata.width == 320
    assert metadata.height == 240
    assert 2.5 <= metadata.duration <= 3.5
    assert metadata.fps == pytest.approx(10.0, abs=0.6)
    assert metadata.frame_count >= 25


def test_probe_unreadable_file():
    metadata = probe_video("definitely_missing_file.avi")
    assert not metadata.is_readable()


# ======================================================================
# Smart sampler
# ======================================================================
def _frame(num: int, color: int, noise: float = 0.0):
    img = np.full((100, 100, 3), color, dtype=np.uint8)
    if noise > 0:
        img = (img.astype(np.float32) + np.random.rand(100, 100, 3) * noise *
               255).clip(0, 255).astype(np.uint8)
    return num, num / 10.0, img


def test_sampler_detects_scene_change():
    sampler = SmartFrameSampler(scene_change_threshold=0.5, motion_threshold=0.9)
    frames = [
        _frame(0, 10),
        _frame(1, 10),
        _frame(2, 220),    # scene change
        _frame(3, 220),
    ]
    selected = sampler.select(iter(frames), total_frames=len(frames))
    scene_frames = [s for s in selected if s.is_scene_change]
    assert any(s.frame_number == 2 for s in scene_frames)


def test_sampler_motion_anchor_and_quiet():
    sampler = SmartFrameSampler(motion_threshold=0.15, keyframe_gap=2)
    frames = [
        _frame(0, 10),
        _frame(1, 10),
        _frame(2, 10),
        _frame(3, 10),
        _frame(4, 10),
    ]
    selected = sampler.select(iter(frames), total_frames=5)
    # gap anchor keeps coverage in a fully static segment
    assert len(selected) >= 3
    assert selected[0].frame_number == 0


def test_sampler_empty_fallback():
    sampler = SmartFrameSampler()
    selected = sampler.select(iter([]), total_frames=100)
    assert len(selected) == 1
    assert selected[0].frame_number == 0


def test_sampler_frame_step():
    sampler = SmartFrameSampler(sampling_interval=0.5)
    assert sampler.frame_step(24) == 12
    assert sampler.frame_step(0) == 1


# ======================================================================
# ByteTrack
# ======================================================================
def test_iou_xyxy():
    a = np.array([0.0, 0.0, 10.0, 10.0])
    assert iou_xyxy(a, a) == pytest.approx(1.0)
    b = np.array([5.0, 0.0, 15.0, 10.0])
    assert iou_xyxy(a, b) == pytest.approx(0.3333, abs=1e-3)
    c = np.array([100.0, 100.0, 110.0, 110.0])
    assert iou_xyxy(a, c) == 0.0


def test_tracker_keeps_identity_across_frames():
    tracker = ByteTrackTracker()
    box_a = [10, 10, 60, 70]
    box_b = [100, 20, 150, 90]
    for f in (0, 1, 2, 3):
        tracker.update(
            [
                {"box": [box_a[0] + f * 2, box_a[1], box_a[2] + f * 2, box_a[3]],
                 "confidence": 0.9},
                {"box": [box_b[0] + f * 2, box_b[1], box_b[2] + f * 2, box_b[3]],
                 "confidence": 0.92},
            ],
            frame_number=f,
            timestamp=f * 0.1,
        )
    confirmed = [t for t in tracker.tracks if t.is_confirmed]
    assert len(confirmed) == 2
    ids = {t.track_id for t in confirmed}
    assert len(ids) == 2
    for t in confirmed:
        assert t.frames_count == 4
        assert t.first_seen == 0.0
        assert t.last_seen == pytest.approx(0.3)
        assert len(t.movement_points) == 4


def test_tracker_recovers_track_after_miss():
    tracker = ByteTrackTracker(max_missed=10)
    box = lambda dx: [10 + dx, 10, 60 + dx, 70]
    for f in range(3):
        tracker.update([{"box": box(f * 2), "confidence": 0.9}], f, f * 0.1)
    ids_before = [t.track_id for t in tracker.tracks]
    # object disappears for 3 frames
    for f in range(3, 6):
        tracker.update([], f, f * 0.1)
    # reappears -> should reattach to the same track
    tracker.update([{"box": box(10), "confidence": 0.9}], 6, 0.6)
    track = tracker.tracks[0]
    assert track.track_id == ids_before[0]
    assert track.frames_count == 4


def test_tracker_terminates_lost_tracks():
    tracker = ByteTrackTracker(max_missed=3)
    tracker.update([{"box": [0, 0, 30, 50], "confidence": 0.9}], 0, 0.0)
    for f in range(1, 8):
        tracker.update([], f, f * 0.1)
    assert len(tracker.tracks) == 0


def test_tracker_first_frame_creates_tentative_track():
    tracker = ByteTrackTracker()
    tracker.update([{"box": [0, 0, 30, 50], "confidence": 0.9}], 0, 0.0)
    assert not tracker.tracks[0].is_confirmed  # needs TRACK_MIN_HITS frames


def test_strack_box_state():
    track = STrack([10.0, 10.0, 60.0, 70.0], 0.9, max_missed=5)
    predicted = track.current_box()
    assert predicted[0] >= 10.0 - 1e-6  # prediction around the initial box
    track.update([12.0, 10.0, 62.0, 70.0], 0.95, 1, 0.1)
    assert track.frames_count == 1
    assert track.last_seen == pytest.approx(0.1)


# ======================================================================
# Pipeline integration (stub face service, no model download)
# ======================================================================
class _StubFaceService:
    """No-op face service: never detects, so no models are loaded."""

    def detect_faces(self, image, min_confidence=None):
        return []


def test_pipeline_end_to_end(sample_video_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.ai.cctv_engine.services.cctv_pipeline import CCTVPipeline
    from backend.repositories.cctv_repository import CCTVRepository

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        repo = CCTVRepository(db)
        record = repo.create_video(
            filename=os.path.basename(sample_video_path),
            file_path=sample_video_path,
            file_size=os.path.getsize(sample_video_path),
        )
        pipeline = CCTVPipeline(db=db, face_service=_StubFaceService())
        report = pipeline.process(record.id)
        assert report.frames_selected > 1
        assert pipeline.repo.get_video(record.id).processing_status == "completed"
        assert pipeline.repo.count_frames(record.id) == report.frames_selected
        # validation metadata persisted
        video = pipeline.repo.get_video(record.id)
        assert video.duration > 0
        assert video.width == 320
        assert video.height == 240
    finally:
        db.close()


def test_pipeline_missing_video_raises():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.ai.cctv_engine.services.cctv_pipeline import CCTVPipeline

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        with pytest.raises(FileNotFoundError):
            CCTVPipeline(db=db).process(9999)
    finally:
        db.close()


# ======================================================================
# Repository
# ======================================================================
def test_repository_crud_and_search_filters(sample_video_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.repositories.cctv_repository import CCTVRepository

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        repo = CCTVRepository(db)
        video = repo.create_video(
            filename="cam1_a.mp4", file_path=sample_video_path,
            file_size=1234, sha256="abc123", camera_id="CAM-01",
        )
        repo.set_video_probe(video.id, {
            "duration": 30.0, "fps": 10.0, "width": 320, "height": 240,
            "codec": "h264",
        })
        track = repo.create_track(
            video_id=video.id, track_id=1, entry_timestamp=2.0,
            exit_timestamp=8.0, first_seen=20, last_seen=80,
            frames_count=6,
            movement=[{"frame": 20, "t": 2.0, "x": 10, "y": 10}],
        )
        face = repo.create_face(
            track_pk_id=track.id, frame_number=40, timestamp=4.0,
            quality_score=85.5, confidence=0.97,
            image_path="/tmp/face1.jpg", box=[1, 2, 30, 40], is_best=True,
        )
        repo.set_track_best_face(track.id, face.id)

        assert repo.count_videos() == 1
        assert repo.count_tracks(video.id) == 1
        assert repo.count_faces(video.id) == 1
        assert repo.get_video_by_sha256("abc123").id == video.id

        hits = repo.search_faces(
            video_id=video.id, min_quality=80.0, limit=10
        )
        assert len(hits) == 1 and hits[0].id == face.id

        # delete cascades
        repo.delete_video(video.id)
        assert repo.count_videos() == 0
        assert repo.count_faces() == 0
        assert repo.count_tracks() == 0
    finally:
        db.close()


def test_repository_analytics(sample_video_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.repositories.cctv_repository import CCTVRepository

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        repo = CCTVRepository(db)
        video = repo.create_video(
            filename="a.mp4", file_path=sample_video_path, file_size=2048,
        )
        repo.update_processing(video.id, "completed", progress=100.0)
        stats = repo.analytics()
        assert stats["total_videos"] == 1
        assert stats["processed_videos"] == 1
        assert stats["storage_bytes"] >= 2048
    finally:
        db.close()


# ======================================================================
# Re-processing safety: analysis wipe + error-message lifecycle
# ======================================================================
def test_reprocess_clears_previous_analysis():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.repositories.cctv_repository import CCTVRepository

    import backend.ai.face_engine.models.schemas as schemas

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        repo = CCTVRepository(db)
        video = repo.create_video(filename="cam1_a.mp4", file_path="/tmp/a.mp4",
                                  file_size=1234, sha256="xyz")
        track = repo.create_track(video.id, 1, 1.0, 2.0, 10, 20, 3, [])
        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)
        repo.create_face(
            track_pk_id=track.id, frame_number=15, timestamp=1.5,
            quality_score=90.0, confidence=0.95, image_path="/tmp/f.jpg",
            box=None, is_best=True,
            embedding=schemas.FaceEmbedding(
                vector=vec, model_name="arcface-w600k_r50", dimension=512
            ),
        )
        repo.create_frame(video.id, 0, 0.0)

        assert repo.count_frames(video.id) == 1
        assert repo.count_tracks(video.id) == 1
        assert repo.count_faces(video.id) == 1
        assert repo.count_embeddings() == 1

        repo.delete_analysis(video.id)

        assert repo.count_frames(video.id) == 0
        assert repo.count_tracks(video.id) == 0
        assert repo.count_faces(video.id) == 0
        assert repo.count_embeddings() == 0
        assert repo.get_video(video.id) is not None
    finally:
        db.close()


def test_reset_stale_processing_flags_unfinished_jobs():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.repositories.cctv_repository import CCTVRepository

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        repo = CCTVRepository(db)
        queued = repo.create_video(filename="q.mp4", file_path="/tmp/q.mp4",
                                   file_size=100)
        busy = repo.create_video(filename="b.mp4", file_path="/tmp/b.mp4",
                                 file_size=100)
        done = repo.create_video(filename="d.mp4", file_path="/tmp/d.mp4",
                                 file_size=100)
        repo.update_processing(queued.id, "queued", progress=0.0)
        repo.update_processing(busy.id, "processing", progress=42.0)
        repo.update_processing(done.id, "completed", progress=100.0)

        fixed = repo.reset_stale_processing()

        assert fixed == 2
        q = repo.get_video(queued.id)
        b = repo.get_video(busy.id)
        d = repo.get_video(done.id)
        assert q.processing_status == "failed"
        assert "server restart" in q.error_message
        assert b.processing_status == "failed"
        assert d.processing_status == "completed"
        assert repo.reset_stale_processing() == 0
    finally:
        db.close()


def test_update_processing_clears_stale_error_message():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.repositories.cctv_repository import CCTVRepository

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        repo = CCTVRepository(db)
        video = repo.create_video(filename="a.mp4", file_path="/tmp/a.mp4",
                                  file_size=100)
        repo.update_processing(video.id, "failed", error="UNIQUE constraint failed")
        assert repo.get_video(video.id).error_message == "UNIQUE constraint failed"
        repo.update_processing(video.id, "queued")
        assert repo.get_video(video.id).error_message is None
        repo.update_processing(video.id, "completed", progress=100.0)
        assert repo.get_video(video.id).error_message is None
        assert repo.get_video(video.id).processing_progress == 100.0
    finally:
        db.close()


# ======================================================================
# Historical face search (similarity round-trip)
# ======================================================================
def test_face_search_similarity_roundtrip():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.session import Base
    from backend.repositories.cctv_repository import CCTVRepository
    from backend.ai.cctv_engine.face_search.face_search_service import (
        HistoricalFaceSearch,
    )

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        repo = CCTVRepository(db)
        video = repo.create_video(filename="v.mp4", file_path="/tmp/v.mp4",
                                  camera_id="CAM-01")
        track = repo.create_track(video.id, 1, 1.0, 2.0, 10, 20, 3, [])
        vec = np.random.rand(512).astype(np.float32)
        vec = vec / np.linalg.norm(vec)
        repo.list_embeddings()
        face = repo.create_face(
            track_pk_id=track.id, frame_number=15, timestamp=1.5,
            quality_score=90.0, confidence=0.95, image_path="/tmp/f.jpg",
            box=None, is_best=True,
            embedding=__import__(
                "backend.ai.face_engine.models.schemas", fromlist=["FaceEmbedding"]
            ).FaceEmbedding(vector=vec, model_name="arcface-w600k-r50", dimension=512),
        )
        assert repo.count_embeddings() == 1

        searcher = HistoricalFaceSearch(db)
        hits = searcher.search_by_embedding(vec.tolist(), top_k=5, threshold=0.9)
        assert len(hits) >= 1
        top = hits[0]
        assert top.face_id == face.id
        assert top.score > 0.99
        assert top.video_id == video.id
        assert top.camera_id == "CAM-01"

        filtered = searcher.search_by_embedding(
            vec.tolist(), top_k=5, threshold=0.9, video_id=999
        )
        assert filtered == []

        # regression: a *correct* video_id filter must not discard hits
        scoped = searcher.search_by_embedding(
            vec.tolist(), top_k=5, threshold=0.9, video_id=video.id
        )
        assert len(scoped) >= 1
        assert scoped[0].face_id == face.id
    finally:
        db.close()