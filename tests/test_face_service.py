"""Unit tests for FaceService orchestration with fake AI components."""
import pytest

from backend.ai.face_engine.quality.assessor import FaceQualityAssessor
from backend.ai.face_engine.services.face_service import FaceService
from backend.utils.exceptions import (
    LowQualityImageError,
    MultipleFacesError,
    NoFaceFoundError,
)
from tests.conftest import (
    make_aligned_face,
    make_embedding,
    make_face_detection,
    make_image,
    make_quality,
)


class FakeDetector:
    """Deterministic detector returning configurable detections."""

    def __init__(self, detections):
        self._detections = detections

    model_name = "fake-detector"

    def detect(self, image):
        return list(self._detections)


class FakeAligner:
    model_name = "fake-aligner"

    def align(self, image, detection, size=None):
        return make_aligned_face(image, detection)


class FakeEmbedder:
    """Deterministic embedder (16-d vectors)."""

    model_name = "fake-arcface-16"

    def __init__(self, seed=1):
        self._seed = seed

    def generate(self, aligned_face):
        return make_embedding(self._seed, dim=16)

    def generate_batch(self, aligned_faces):
        return [self.generate(f) for f in aligned_faces]


def make_service(detections):
    return FaceService(
        detector=FakeDetector(detections),
        aligner=FakeAligner(),
        embedding_generator=FakeEmbedder(),
    )


class TestDetection:
    def test_detect_single_face(self):
        svc = make_service([make_face_detection(confidence=0.9)])
        faces = svc.detect_faces(make_image())
        assert len(faces) == 1
        assert faces[0].confidence == pytest.approx(0.9)

    def test_detect_multiple_faces_sorted_by_confidence(self):
        dets = [
            make_face_detection(confidence=0.6, face_id=1),
            make_face_detection(confidence=0.9, face_id=0),
        ]
        faces = make_service(dets).detect_faces(make_image())
        assert [f.confidence for f in faces] == [0.9, 0.6]

    def test_min_confidence_filter(self):
        dets = [make_face_detection(confidence=0.45), make_face_detection(confidence=0.95)]
        faces = make_service(dets).detect_faces(make_image(), min_confidence=0.5)
        assert len(faces) == 1

    def test_no_faces_raises_no_face_error(self):
        svc = make_service([])
        with pytest.raises(NoFaceFoundError):
            svc.detect_single_face(make_image())

    def test_multiple_faces_raise_multiple_faces_error(self):
        svc = make_service([make_face_detection(), make_face_detection(box=(10, 10, 50, 60))])
        with pytest.raises(MultipleFacesError):
            svc.detect_single_face(make_image(), enforce_single=True)

    def test_multiple_faces_allowed_when_relaxed(self):
        svc = make_service([make_face_detection(), make_face_detection(box=(10, 10, 50, 60))])
        face = svc.detect_single_face(make_image(), enforce_single=False)
        assert face is not None


class TestPipeline:
    def test_full_pipeline(self):
        det = make_face_detection(confidence=0.95)
        result = make_service([det]).process_image(make_image(), compute_embeddings=True)
        assert len(result["detections"]) == 1
        assert len(result["embeddings"]) == 1
        assert result["crops"] is not None

    def test_quality_gate_rejects_bad_faces(self):
        det = make_face_detection(confidence=0.95)
        svc = make_service([det])

        class LowQualityAssessor(FaceQualityAssessor):
            def assess(self, image, detection, aligned=None, transform_matrix=None):
                return make_quality(score=5.0, is_blurred=True)

        svc.quality_assessor = LowQualityAssessor()
        with pytest.raises(LowQualityImageError):
            svc.process_image(make_image(), compute_embeddings=True, min_quality=30.0)

    def test_face_id_preserved(self):
        det = make_face_detection(confidence=0.95, face_id=3)
        result = make_service([det]).process_image(make_image())
        assert result["detections"][0].face_id == 3


class TestCompare:
    def test_identical_embeddings_match(self):
        svc = make_service([])
        a = make_embedding(7, dim=16)
        result = svc.compare_faces(a.vector, a.vector)
        assert result.is_match is True
        assert result.similarity_score == pytest.approx(1.0, abs=1e-6)


class TestDuplicateCheck:
    def test_duplicate_flagged(self):
        embedding = make_embedding(5, dim=16)
        flags = FaceService.check_duplicate(
            [embedding], [make_embedding(5, dim=16).vector]
        )
        assert flags == [True]

    def test_no_duplicate(self):
        flags = FaceService.check_duplicate(
            [make_embedding(2, dim=16)], [make_embedding(1, dim=16).vector]
        )
        assert flags == [False]