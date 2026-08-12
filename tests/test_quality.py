"""Unit tests for the face quality assessment engine."""
import cv2
import numpy as np
import pytest

from backend.ai.face_engine.quality.assessor import FaceQualityAssessor
from tests.conftest import make_face_detection, make_image


@pytest.fixture
def assessor():
    return FaceQualityAssessor()


def make_crisp_image():
    """High-contrast, textured synthetic face-region image."""
    rng = np.random.RandomState(11)
    img = rng.randint(40, 215, (200, 200, 3), dtype=np.uint8)
    return img


def make_blurred_image():
    img = make_crisp_image()
    return cv2.GaussianBlur(img, (25, 25), 12)


class TestBlurScore:
    def test_sharp_image_scores_high(self, assessor):
        img = make_crisp_image()
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        assert q.blur_score > 80.0
        assert q.is_blurred is False

    def test_blurred_image_scores_low(self, assessor):
        img = make_blurred_image()
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        assert q.blur_score < 40.0
        assert q.is_blurred is True


class TestBrightness:
    def test_dark_image_low_brightness_score(self, assessor):
        img = make_image(color=(12, 12, 12), width=160, height=160)
        det = make_face_detection(box=(30, 30, 100, 100))
        q = assessor.assess(img, det)
        assert q.brightness < 40
        assert q.is_low_light is True
        assert q.brightness_score < 60

    def test_bright_image_scores_high(self, assessor):
        img = make_image(color=(140, 140, 140), width=160, height=160)
        det = make_face_detection(box=(30, 30, 100, 100))
        q = assessor.assess(img, det)
        assert q.brightness_score > 80


class TestResolution:
    def test_tiny_face_flagged(self, assessor):
        img = make_image(color=(120, 120, 120), width=60, height=60)
        det = make_face_detection(box=(10, 10, 30, 34))
        q = assessor.assess(img, det)
        assert q.is_tiny is True

    def test_large_face_high_resolution_score(self, assessor):
        img = make_image(color=(120, 120, 120), width=220, height=220)
        det = make_face_detection(box=(50, 50, 150, 180))
        q = assessor.assess(img, det)
        assert q.resolution_score > 90


class TestPose:
    def test_frontal_face_high_pose_score(self, assessor):
        img = make_image(color=120)
        det = make_face_detection(box=(40, 40, 100, 120), yaw=0.0)
        q = assessor.assess(img, det)
        assert q.pose_score > 90
        assert q.pose.yaw <= 5.0

    def test_side_profile_low_pose_score(self, assessor):
        img = make_image(color=120)
        det = make_face_detection(box=(40, 40, 100, 120), yaw=55.0)
        q = assessor.assess(img, det)
        assert q.pose.yaw > 30
        assert q.pose_score < 60


class TestOverallScore:
    def test_good_face_scores_high(self, assessor):
        img = make_crisp_image()
        det = make_face_detection(box=(40, 40, 120, 120), confidence=0.99)
        q = assessor.assess(img, det)
        assert q.score > 80.0

    def test_bad_face_scores_low(self, assessor):
        img = make_blurred_image()
        det = make_face_detection(box=(40, 40, 80, 100))
        q = assessor.assess(img, det)
        assert q.score < 50.0

    def test_flags_are_booleans(self, assessor):
        img = make_crisp_image()
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        assert all(isinstance(f, bool) for f in (
            q.is_occluded, q.is_tiny, q.is_low_light, q.is_blurred,
            q.is_eyes_closed, q.is_overlapping,
        ))

    def test_python_native_scalars_for_json(self, assessor):
        img = make_crisp_image()
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        payload = q.to_dict()
        assert isinstance(payload["score"], float)
        assert isinstance(payload["resolution"], int)
        assert isinstance(payload["pose"]["yaw"], float)
        assert isinstance(payload["eyes_open_score"], float)


class TestEyeOpenness:
    def test_uniform_face_flagged_closed(self, assessor):
        # No texture anywhere => eye windows have near-zero gradient
        img = np.full((200, 200, 3), 120, dtype=np.uint8)
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        assert q.is_eyes_closed is True
        assert q.eyes_open_score < 30.0

    def test_textured_face_flagged_open(self, assessor):
        img = make_crisp_image()
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        assert q.is_eyes_closed is False
        assert q.eyes_open_score > 50.0

    def test_closed_eyes_caps_overall_score(self, assessor):
        img = np.full((200, 200, 3), 120, dtype=np.uint8)
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess(img, det)
        assert q.score <= 40.0


class TestOverlap:
    def test_overlapping_boxes_flagged(self, assessor):
        img = make_crisp_image()
        det_a = make_face_detection(box=(40, 40, 120, 120), face_id=0)
        det_b = make_face_detection(box=(50, 50, 120, 120), face_id=1)
        qa, qb = assessor.assess_batch(img, [det_a, det_b])
        assert qa.is_overlapping is True
        assert qb.is_overlapping is True

    def test_distant_boxes_not_flagged(self, assessor):
        img = make_crisp_image()
        det_a = make_face_detection(box=(40, 40, 100, 100), face_id=0)
        det_b = make_face_detection(box=(400, 40, 100, 100), face_id=1)
        qa, qb = assessor.assess_batch(img, [det_a, det_b])
        assert qa.is_overlapping is False
        assert qb.is_overlapping is False

    def test_single_face_never_overlapping(self, assessor):
        img = make_crisp_image()
        det = make_face_detection(box=(40, 40, 120, 120))
        q = assessor.assess_batch(img, [det])[0]
        assert q.is_overlapping is False