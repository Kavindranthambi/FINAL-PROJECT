"""
Frame preprocessing for the live pipeline.

Reuses the Sprint 3 preprocessing stack (ImagePreprocessor) so frames fed
to the detector are downscaled and contrast-enhanced consistently with
the rest of the system.
"""
from __future__ import annotations

import numpy as np

from backend.ai.face_engine.preprocessing.preprocessor import ImagePreprocessor


class FramePreprocessor:
    """Stateless lightweight frame transforms applied before detection."""

    def __init__(self, max_side: int = 1280, enhance: bool = True):
        self.max_side = int(max_side)
        self.enhance = bool(enhance)

    def process(self, frame: np.ndarray) -> np.ndarray:
        if frame is None or frame.size == 0:
            raise ValueError("Cannot preprocess an empty frame")
        out = ImagePreprocessor.resize(frame, max_side=self.max_side)
        if self.enhance and out.dtype == np.uint8:
            out = ImagePreprocessor.histogram_equalization(out)
        return out
