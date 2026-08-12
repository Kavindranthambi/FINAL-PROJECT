"""
Aligner factory - returns the configured alignment strategy.
"""
from __future__ import annotations

from backend.ai.face_engine.alignment.aligner import FaceAligner
from backend.ai.face_engine.alignment.similarity_aligner import SimilarityTransformAligner


def create_aligner() -> FaceAligner:
    """Create the face aligner used by the engine (similarity-transform)."""
    return SimilarityTransformAligner()
