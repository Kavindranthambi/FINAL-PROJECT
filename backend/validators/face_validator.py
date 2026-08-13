"""
Face result validators - enforce business rules on AI output.

Used by enrollment flows: single-face enforcement, quality gates and
duplicate rejection, with consistent, actionable error messages.
"""
from __future__ import annotations

from typing import List, Optional

from backend.ai.face_engine.models.schemas import FaceDetection, FaceQuality
from backend.config.config import settings
from backend.utils.exceptions import (
    LowQualityImageError,
    MultipleFacesError,
    NoFaceFoundError,
)


def require_at_least_one_face(detections: List[FaceDetection]) -> None:
    """Raise NoFaceFoundError when no faces were detected."""
    if not detections:
        raise NoFaceFoundError("No face detected in the provided image")


def require_single_face(detections: List[FaceDetection], enforce: bool = True) -> None:
    """Raise MultipleFacesError when more than one face is present."""
    if enforce and len(detections) > 1:
        raise MultipleFacesError(
            f"{len(detections)} faces detected. Exactly one face is required for "
            "this operation - submit a single-person photograph."
        )


def require_quality_above(
    qualities: List[FaceQuality],
    min_score: Optional[float] = None,
) -> None:
    """Raise LowQualityImageError when the best face fails the quality gate."""
    if not qualities:
        raise NoFaceFoundError("No face detected in the provided image")
    min_score = min_score if min_score is not None else settings.AI_MIN_QUALITY_SCORE
    best = max(q.score for q in qualities)
    if best < min_score:
        worst_flags = [
            key
            for q in qualities
            for key, flag in (
                ("blurred", q.is_blurred),
                ("tiny", q.is_tiny),
                ("low_light", q.is_low_light),
                ("occluded", q.is_occluded),
            )
            if flag
        ]
        reasons = ", ".join(sorted(set(worst_flags))) or "quality"
        raise LowQualityImageError(
            f"Best face quality {best:.1f} is below the minimum {min_score:.1f} "
            f"(reasons: {reasons}). Provide a clearer, frontal photo."
        )
