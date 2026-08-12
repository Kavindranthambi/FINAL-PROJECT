"""Pytest fixtures & shared fakes for the AI Face Engine test suite."""
import sys
import os
import uuid

import numpy as np
import pytest

# Ensure the workspace root is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from backend.ai.face_engine.models.schemas import (  # noqa: E402
    AlignedFace,
    ComparisonResult,
    FaceBox,
    FaceDetection,
    FaceEmbedding,
    FaceLandmarks,
    FaceQuality,
    Point,
    PoseAngles,
    vector_l2_norm,
)


# ----------------------------------------------------------------------
# Synthetic image helpers
# ----------------------------------------------------------------------
def make_image(width: int = 320, height: int = 240, color: tuple = (128, 128, 128)) -> np.ndarray:
    """Synthetic BGR image with a value gradient + noise (texture)."""
    img = np.full((height, width, 3), color, dtype=np.uint8)
    img += np.random.randint(0, 20, size=img.shape, dtype=np.uint8)
    return img


def make_face_detection(
    box=(50, 40, 120, 150),
    confidence: float = 0.95,
    yaw: float = 0.0,
    model: str = "test-detector",
    face_id: int = 0,
) -> FaceDetection:
    """Realistic synthetic detection with 5 landmarks inside *box*."""
    x, y, w, h = box
    lx, ly = x + 0.30 * w, y + 0.33 * h
    rx, ry = x + 0.70 * w, y + 0.33 * h
    nx = x + 0.50 * w + (yaw / 30.0) * 0.15 * w
    return FaceDetection(
        face_id=face_id,
        box=FaceBox(x=x, y=y, width=w, height=h),
        confidence=confidence,
        landmarks=FaceLandmarks(
            left_eye=Point(lx, ly),
            right_eye=Point(rx, ry),
            nose=Point(nx, y + 0.50 * h),
            mouth_left=Point(x + 0.40 * w, y + 0.68 * h),
            mouth_right=Point(x + 0.60 * w, y + 0.68 * h),
        ),
        detection_model=model,
    )


def make_quality(**overrides) -> FaceQuality:
    defaults = dict(
        score=80.0, blur_score=80.0, sharpness=40.0, brightness=128.0,
        brightness_score=100.0, resolution=96, resolution_score=100.0,
        pose=PoseAngles(0, 0, 0), pose_score=100.0,
        detection_confidence=0.95, detection_score=100.0,
        is_occluded=False, is_tiny=False, is_low_light=False, is_blurred=False,
        is_duplicate=False,
    )
    defaults.update(overrides)
    return FaceQuality(**defaults)


def make_embedding(seed: int = 1, dim: int = 8) -> FaceEmbedding:
    """Deterministic pseudo-random normalized embedding (small dim for tests)."""
    rng = np.random.RandomState(seed)
    vec = vector_l2_norm(rng.randn(dim).astype(np.float32))
    return FaceEmbedding(vector=vec, model_name="test-arcface", dimension=dim)


def make_aligned_face(source: np.ndarray, detection: FaceDetection) -> AlignedFace:
    x, y, w, h = detection.box.x, detection.box.y, detection.box.width, detection.box.height
    crop = source[int(y):int(y + h), int(x):int(x + w)]
    if crop.size == 0:
        crop = np.zeros((32, 32, 3), dtype=np.uint8)
    import cv2
    resized = cv2.resize(crop, (16, 16), interpolation=cv2.INTER_AREA)
    return AlignedFace(
        face_id=detection.face_id,
        image=resized,
        transform_matrix=np.eye(2, 3, dtype=np.float64),
        source_box=detection.box,
    )


@pytest.fixture
def random_seed_images():
    """Return a deterministic synthetic image pair."""
    rng = np.random.RandomState(42)
    img_a = rng.randint(0, 255, (120, 120, 3), dtype=np.uint8)
    img_b = rng.randint(0, 255, (160, 90, 3), dtype=np.uint8)
    return img_a, img_b


@pytest.fixture(scope="session")
def deterministic_embeddings():
    """Fixed reference vectors for similarity/index tests."""
    rng = np.random.RandomState(7)
    return {
        "a": vector_l2_norm(rng.randn(512).astype(np.float32)),
        "b": vector_l2_norm(rng.randn(512).astype(np.float32)),
    }