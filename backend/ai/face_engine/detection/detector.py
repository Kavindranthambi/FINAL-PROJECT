"""
Abstract face detector contract.

Any detection backend (InsightFace RetinaFace, YOLOv11n-Face, etc.) must
implement :meth:`FaceDetector.detect` and return normalized domain objects
(:class:`FaceDetection`). Consumers depend only on this interface
(Dependency Inversion Principle).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

import numpy as np

from backend.ai.face_engine.models.schemas import FaceDetection


class FaceDetector(ABC):
    """Strategy interface implemented by concrete detection backends."""

    @abstractmethod
    def detect(self, image: np.ndarray) -> List[FaceDetection]:
        """
        Detect all faces in an RGB/BGR image.

        Args:
            image: HxWx3 uint8 image (BGR convention).

        Returns:
            List of :class:`FaceDetection` sorted by confidence descending.
            Empty list when no faces are present.

        Raises:
            AIPipelineError subclasses on invalid/corrupted input.
        """

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Human-readable detector identifier used in logs and metadata."""
