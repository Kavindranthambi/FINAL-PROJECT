"""
Abstract face aligner contract.

An aligner maps a detected face (bounding box + 5 landmarks) to a
canonical frontal crop of fixed size, correcting rotation, tilt and
perspective. Consumers depend on this interface only.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from backend.ai.face_engine.models.schemas import (
    AlignedFace,
    FaceDetection,
)


class FaceAligner(ABC):
    """Strategy interface implemented by concrete alignment backends."""

    @abstractmethod
    def align(
        self,
        image: np.ndarray,
        detection: FaceDetection,
        size: int | None = None,
    ) -> AlignedFace:
        """
        Align the face of *detection* found in *image*.

        Args:
            image: HxWx3 uint8 source image.
            detection: face detection belonging to this image.
            size: square output size (defaults to engine config).

        Returns:
            :class:`AlignedFace` with a size x size crop.
        """
