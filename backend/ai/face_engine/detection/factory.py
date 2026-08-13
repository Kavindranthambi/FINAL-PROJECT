"""
Detector factory - selects the concrete detection backend from settings.

Consumers must obtain detectors through this factory (or through the
FaceService) so the backend can be replaced at runtime without changing
any caller.
"""
from __future__ import annotations

import os

from backend.ai.face_engine.detection.detector import FaceDetector
from backend.ai.face_engine.detection.insightface_detector import (
    InsightFaceDetector,
    YOLOFaceDetector,
)
from backend.ai.face_engine.models.model_manager import ModelManager


def create_detector(model_manager: ModelManager = None) -> FaceDetector:
    """Create the face detector configured by the environment."""
    model_manager = model_manager or ModelManager.get_instance()
    backend = os.getenv("AI_DETECTOR_BACKEND", "insightface").strip().lower()

    if backend == "yolo":
        return YOLOFaceDetector(model_manager)
    return InsightFaceDetector(model_manager)
