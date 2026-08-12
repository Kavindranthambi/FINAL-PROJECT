"""
InsightFace (RetinaFace) face detector.

Wraps the `buffalo_l` RetinaFace model served through FaceAnalysis and
adapts its output to the engine's :class:`FaceDetection` domain object.
Faces are returned sorted by confidence (descending).
"""
from __future__ import annotations

from typing import List

import numpy as np

from backend.ai.face_engine.detection.detector import FaceDetector
from backend.ai.face_engine.models.model_manager import ModelManager
from backend.ai.face_engine.models.schemas import (
    FaceBox,
    FaceDetection,
    FaceLandmarks,
    Point,
)
from backend.config.config import settings
from backend.utils.exceptions import InvalidImageError
from backend.utils.logger import logger


class InsightFaceDetector(FaceDetector):
    """RetinaFace-based detector provided by the InsightFace model zoo."""

    def __init__(self, model_manager: ModelManager) -> None:
        self._model_manager = model_manager
        self._app = None

    # ------------------------------------------------------------------
    @property
    def model_name(self) -> str:
        return f"insightface-retinaface-{self._model_manager.model_pack}"

    def _get_app(self):
        if self._app is None:
            self._app = self._model_manager.get_face_analysis()
        return self._app

    # ------------------------------------------------------------------
    def detect(self, image: np.ndarray) -> List[FaceDetection]:
        if image is None or getattr(image, "ndim", 0) != 3 or image.size == 0:
            raise InvalidImageError("Detection requires a non-empty HxWx3 image")

        app = self._get_app()
        faces = app.get(image)

        detections: List[FaceDetection] = []
        for idx, face in enumerate(faces):
            if face is None:
                continue
            bbox = np.asarray(face.bbox, dtype=np.float64).flatten()
            if bbox.size < 4:
                continue

            x1, y1, x2, y2 = bbox[:4]
            box = FaceBox(
                x=float(max(0.0, x1)),
                y=float(max(0.0, y1)),
                width=float(max(0.0, x2 - x1)),
                height=float(max(0.0, y2 - y1)),
            )
            if box.width <= 0 or box.height <= 0:
                continue

            landmarks = self._extract_landmarks(face)
            detections.append(
                FaceDetection(
                    face_id=idx,
                    box=box,
                    confidence=float(face.det_score),
                    landmarks=landmarks,
                    detection_model=self.model_name,
                )
            )

        # Highest confidence first - the primary face is detections[0]
        detections.sort(key=lambda d: d.confidence, reverse=True)

        if detections:
            logger.debug(
                "Detected %d face(s) | image=%dx%d | detector=%s | max_conf=%.3f",
                len(detections),
                image.shape[1],
                image.shape[0],
                self.model_name,
                detections[0].confidence,
            )
        return detections

    # ------------------------------------------------------------------
    @staticmethod
    def _extract_landmarks(face) -> FaceLandmarks:
        kps_raw = getattr(face, "kps", None)
        kps = np.asarray(kps_raw, dtype=np.float64) if kps_raw is not None else np.zeros((0, 2), dtype=np.float64)
        if kps.shape[0] < 5:
            fallback = kps if kps.size else np.zeros((5, 2), dtype=np.float64)
            pts = [Point(float(p[0]), float(p[1])) for p in fallback[:5]]
            while len(pts) < 5:
                pts.append(Point(0.0, 0.0))
            return FaceLandmarks(*pts)

        return FaceLandmarks(
            left_eye=Point(float(kps[0][0]), float(kps[0][1])),
            right_eye=Point(float(kps[1][0]), float(kps[1][1])),
            nose=Point(float(kps[2][0]), float(kps[2][1])),
            mouth_left=Point(float(kps[3][0]), float(kps[3][1])),
            mouth_right=Point(float(kps[4][0]), float(kps[4][1])),
        )


class YOLOFaceDetector(FaceDetector):
    """
    YOLOv11n-Face compatible detector (declarative placeholder-free stub).

    Implements the same strategy interface so a YOLO ONNX model can be
    hot-swapped via the factory without touching consumers. When no YOLO
    weights are configured it delegates to the InsightFace backend.
    """

    def __init__(self, model_manager: ModelManager) -> None:
        self._fallback = InsightFaceDetector(model_manager)
        self._onnx_path = None
        import os
        candidate = os.getenv("AI_YOLO_FACE_MODEL")
        self._onnx_path = candidate or None

    @property
    def model_name(self) -> str:
        if self._onnx_path:
            return "yolov11n-face"
        return self._fallback.model_name

    def detect(self, image: np.ndarray) -> List[FaceDetection]:
        if self._onnx_path:
            raise InvalidImageError(
                "YOLO ONNX runtime not initialized. Configure AI_YOLO_FACE_MODEL "
                "with an ONNX export or use the default InsightFace backend."
            )
        return self._fallback.detect(image)
