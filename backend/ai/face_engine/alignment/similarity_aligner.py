"""
Similarity-transform face aligner.

Uses the InsightFace 5-point reference landmarks to estimate an
affine similarity transform (rotation + uniform scale + translation)
that maps the detected landmarks onto canonical positions. This
corrects roll and pitch-induced tilt, normalizes inter-ocular scale,
and produces the exact 112x112 input ArcFace was trained on.

Fallbacks
---------
* Detection without usable landmarks: align using the bounding box
  center and estimated inter-ocular distance.
* Degenerate transforms: return the plain box crop rather than raising.
"""
from __future__ import annotations

import cv2
import numpy as np

from backend.ai.face_engine.alignment.aligner import FaceAligner
from backend.ai.face_engine.constants import REFERENCE_LANDMARKS_112
from backend.ai.face_engine.models.schemas import (
    AlignedFace,
    FaceDetection,
)
from backend.config.config import settings
from backend.utils.logger import logger


class SimilarityTransformAligner(FaceAligner):
    """InsightFace-compatible affine aligner (default production backend)."""

    # 5-point reference layout: left eye, right eye, nose, mouth L, mouth R
    _REFERENCE = np.asarray(REFERENCE_LANDMARKS_112, dtype=np.float64)

    def align(
        self,
        image: np.ndarray,
        detection: FaceDetection,
        size: int | None = None,
    ) -> AlignedFace:
        size = size or settings.AI_ALIGN_SIZE

        landmarks_obj = getattr(detection, "landmarks", None)
        valid = False
        if landmarks_obj is not None:
            landmarks = landmarks_obj.to_numpy()
            valid = bool(
                landmarks.shape == (5, 2)
                and np.isfinite(landmarks).all()
                and landmarks[2].sum() > 0  # nose not at origin (missing-data sentinel)
            )
        else:
            landmarks = np.zeros((0, 2), dtype=np.float64)

        if valid:
            transform = cv2.estimateAffinePartial2D(
                landmarks, self._REFERENCE, method=cv2.LMEDS
            )[0]
        else:
            logger.debug("Missing landmarks, using bbox alignment (face_id=%d)", detection.face_id)
            transform = self._box_transform(detection)

        if transform is None:
            logger.warning("Degenerate alignment transform (face_id=%d), using box crop", detection.face_id)
            return self._box_crop(image, detection, size)

        aligned = cv2.warpAffine(
            image,
            transform,
            (size, size),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(114, 114, 114),
        )

        return AlignedFace(
            face_id=detection.face_id,
            image=aligned,
            transform_matrix=transform,
            source_box=detection.box,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _box_transform(detection: FaceDetection) -> np.ndarray | None:
        """Affine that maps the bbox to a centered square of *size*."""
        box = detection.box
        if box.width <= 0 or box.height <= 0:
            return None
        scale = settings.AI_ALIGN_SIZE / max(box.width, box.height)
        tx = settings.AI_ALIGN_SIZE / 2.0 - (box.x + box.width / 2.0) * scale
        ty = settings.AI_ALIGN_SIZE / 2.0 - (box.y + box.height / 2.0) * scale
        return np.asarray([[scale, 0.0, tx], [0.0, scale, ty]], dtype=np.float64)

    @staticmethod
    def _box_crop(image: np.ndarray, detection: FaceDetection, size: int) -> AlignedFace:
        h, w = image.shape[:2]
        x1 = int(np.clip(detection.box.x, 0, w - 1))
        y1 = int(np.clip(detection.box.y, 0, h - 1))
        x2 = int(np.clip(detection.box.x + detection.box.width, 0, w))
        y2 = int(np.clip(detection.box.y + detection.box.height, 0, h))
        crop = image[y1:y2, x1:x2]
        if crop.size == 0:
            crop = np.zeros((size, size, 3), dtype=np.uint8)
        resized = cv2.resize(crop, (size, size), interpolation=cv2.INTER_CUBIC)
        return AlignedFace(
            face_id=detection.face_id,
            image=resized,
            transform_matrix=np.eye(2, 3, dtype=np.float64),
            source_box=detection.box,
        )
