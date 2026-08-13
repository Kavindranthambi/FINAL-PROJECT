"""
Face quality assessment engine.

Computes a 0-100 quality score from interpretable low-level signals:

* Blur score      - variance of Laplacian over the face crop
* Sharpness       - raw variance-of-Laplacian value
* Brightness      - mean luminance of the crop (0-255)
* Resolution      - minimum crop edge (px)
* Pose angles     - yaw/pitch/roll estimated from the 5 landmarks
* Detection       - detector confidence
* Occlusion       - heuristic: degraded local contrast on the face region
* Flags           - is_tiny / is_low_light / is_blurred / is_duplicate

The overall score is a weighted composition defined in constants.py.
"""
from __future__ import annotations

from typing import Optional

import cv2
import numpy as np

from backend.ai.face_engine.constants import (
    BLUR_VARIANCE_MAX,
    BRIGHTNESS_IDEAL_MAX,
    BRIGHTNESS_IDEAL_MIN,
    EYE_OPENNESS_MAX,
    EYE_OPENNESS_CLOSED_THRESHOLD,
    MIN_DET_CONFIDENCE,
    MIN_FACE_EDGE,
    OVERLAP_IOU_THRESHOLD,
    PITCH_LIMIT_DEG,
    QUALITY_WEIGHTS,
    ROLL_LIMIT_DEG,
    YAW_LIMIT_DEG,
)
from backend.ai.face_engine.models.schemas import (
    FaceDetection,
    FaceQuality,
    PoseAngles,
)
from backend.ai.face_engine.utils.geometry import iou
from backend.ai.face_engine.utils.image_utils import crop_to_box
from backend.config.config import settings
from backend.utils.logger import logger


class FaceQualityAssessor:
    """Computes interpretable quality metrics for a detected face."""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def assess(
        self,
        image: np.ndarray,
        detection: FaceDetection,
        aligned: Optional[np.ndarray] = None,
        transform_matrix: Optional[np.ndarray] = None,
    ) -> FaceQuality:
        """
        Evaluate quality of one face.

        Args:
            image: full source image (HxWx3 uint8).
            detection: the face to evaluate.
            aligned: optional aligned crop; falls back to a tight box crop.
            transform_matrix: 2x3 similarity transform used for alignment;
                enables template-space pose residuals when provided.
        """
        crop = aligned if aligned is not None and aligned.size else crop_to_box(image, detection.box)
        if crop.size == 0:
            crop = np.zeros((32, 32, 3), dtype=np.uint8)

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        sharpness = self._sharpness(gray)
        brightness = float(np.mean(gray))
        min_edge = int(detection.box.min_edge)

        pose = self._estimate_pose(detection, transform_matrix)
        eyes_open_score = self._eyes_open_score(crop, detection)

        components = {
            "sharpness": self._sharpeness_score(sharpness),
            "brightness": self._brightness_score(brightness),
            "resolution": self._resolution_score(min_edge),
            "pose": self._pose_score(pose),
            "detection": self._detection_score(detection.confidence),
        }

        score = self._weighted_score(components)

        # Hard blur gate: a heavily blurred face is unusable for biometric
        # matching no matter how bright/well-posed it is. Cap the overall
        # score so the quality gate rejects it.
        if components["sharpness"] < 20.0:
            score = min(score, 35.0)

        # Closed-eye gate: no usable iris/pupil for identification.
        if eyes_open_score < EYE_OPENNESS_CLOSED_THRESHOLD:
            score = min(score, 40.0)

        quality = FaceQuality(
            score=round(score, 2),
            blur_score=components["sharpness"],
            sharpness=round(sharpness, 3),
            brightness=round(brightness, 2),
            brightness_score=components["brightness"],
            resolution=min_edge,
            resolution_score=components["resolution"],
            pose=pose,
            pose_score=components["pose"],
            detection_confidence=round(detection.confidence, 4),
            detection_score=components["detection"],
            is_occluded=self._is_occluded(crop, gray),
            is_tiny=min_edge < MIN_FACE_EDGE,
            is_low_light=brightness < BRIGHTNESS_IDEAL_MIN * 0.5,
            is_blurred=components["sharpness"] < 20.0,
            eyes_open_score=round(float(np.clip(
                eyes_open_score / EYE_OPENNESS_MAX * 100.0, 0.0, 100.0
            )), 2),
            is_eyes_closed=bool(eyes_open_score < EYE_OPENNESS_CLOSED_THRESHOLD),
        )
        return quality

    # ------------------------------------------------------------------
    # Component scores
    # ------------------------------------------------------------------
    @staticmethod
    def _sharpness(gray: np.ndarray) -> float:
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())

    @staticmethod
    def _sharpeness_score(raw: float) -> float:
        """Map Laplacian variance to 0-100. 100 = very sharp."""
        return float(np.clip(raw / BLUR_VARIANCE_MAX * 100.0, 0.0, 100.0))

    @staticmethod
    def _brightness_score(brightness: float) -> float:
        """100 when luminance is in the ideal band, decays at both extremes."""
        if BRIGHTNESS_IDEAL_MIN <= brightness <= BRIGHTNESS_IDEAL_MAX:
            return 100.0
        if brightness < BRIGHTNESS_IDEAL_MIN:
            return float(np.clip(brightness / BRIGHTNESS_IDEAL_MIN * 100.0, 0.0, 100.0))
        return float(np.clip((255.0 - brightness) / (255.0 - BRIGHTNESS_IDEAL_MAX) * 100.0, 0.0, 100.0))

    @staticmethod
    def _resolution_score(min_edge: int) -> float:
        """100 at >= 4x the minimum edge; linear below."""
        if min_edge >= MIN_FACE_EDGE * 4:
            return 100.0
        return float(np.clip(min_edge / (MIN_FACE_EDGE * 4) * 100.0, 0.0, 100.0))

    @staticmethod
    def _detection_score(confidence: float) -> float:
        if confidence >= 0.9:
            return 100.0
        if confidence <= MIN_DET_CONFIDENCE:
            return 0.0
        return float((confidence - MIN_DET_CONFIDENCE) / (0.9 - MIN_DET_CONFIDENCE) * 100.0)

    @staticmethod
    def _weighted_score(components: dict) -> float:
        total = 0.0
        for key, weight in QUALITY_WEIGHTS.items():
            total += components.get(key, 0.0) * weight
        return float(np.clip(total, 0.0, 100.0))

    # ------------------------------------------------------------------
    # Pose estimation (yaw / pitch / roll from 5 landmarks)
    # ------------------------------------------------------------------
    # ArcFace 112px template geometry (px, from REFERENCE_LANDMARKS_112):
    #   eyes y=51.7, mouth y=92.3, IOD=35.2, nose x centered between eyes
    # Empirically calibrated on real detections: RetinaFace 5-point
    # landmarks map onto the template with (mouth-eye)/IOD ~= 1.02.
    _TEMPLATE_IOD = 35.24
    _TEMPLATE_EYE_MOUTH = 1.02    # empirical frontal baseline
    _PITCH_SPREAD = 0.45

    @classmethod
    def _estimate_pose(
        cls,
        detection: FaceDetection,
        transform_matrix: Optional[np.ndarray] = None,
    ) -> PoseAngles:
        kps = detection.landmarks.to_numpy()
        if kps.shape != (5, 2) or not np.isfinite(kps).all() or kps[2].sum() == 0:
            return PoseAngles()

        if transform_matrix is not None:
            # Map source landmarks into the aligned template space where the
            # frontal geometry is known exactly => cleaner pose residuals
            ones = np.ones((5, 1), dtype=np.float64)
            mapped = (transform_matrix.astype(np.float64) @ np.hstack([kps, ones]).T).T
            return cls._pose_from_points(mapped)

        return cls._pose_from_points(kps)

    @classmethod
    def _pose_from_points(cls, kps: np.ndarray) -> PoseAngles:
        left_eye, right_eye = kps[0], kps[1]
        nose, mouth_l, mouth_r = kps[2], kps[3], kps[4]

        eye_center = (left_eye + right_eye) / 2.0
        mouth_center = (mouth_l + mouth_r) / 2.0
        inter_ocular = float(np.linalg.norm(right_eye - left_eye))
        if inter_ocular < 1e-6:
            return PoseAngles()

        roll = np.degrees(np.arctan2(right_eye[1] - left_eye[1], right_eye[0] - left_eye[0]))

        yaw_ratio = (nose[0] - eye_center[0]) / (0.5 * inter_ocular)
        yaw = float(np.degrees(np.arcsin(float(np.clip(yaw_ratio, -1.0, 1.0)))))

        pitch_ratio = (mouth_center[1] - eye_center[1]) / inter_ocular
        pitch_norm = (pitch_ratio - cls._TEMPLATE_EYE_MOUTH) / cls._PITCH_SPREAD
        pitch = float(np.degrees(np.arcsin(float(np.clip(pitch_norm, -1.0, 1.0)))))

        return PoseAngles(
            yaw=round(yaw, 2),
            pitch=round(pitch, 2),
            roll=round(roll, 2),
        )

    @classmethod
    def _pose_score(cls, pose: PoseAngles) -> float:
        """100 when frontal; penalizes yaw/pitch/roll beyond comfort limits."""
        penalty = 0.0
        penalty += max(0.0, abs(pose.yaw) - YAW_LIMIT_DEG) / YAW_LIMIT_DEG
        penalty += max(0.0, abs(pose.pitch) - PITCH_LIMIT_DEG) / PITCH_LIMIT_DEG
        penalty += max(0.0, abs(pose.roll) - ROLL_LIMIT_DEG) / ROLL_LIMIT_DEG
        return float(np.clip(100.0 - penalty * 100.0, 0.0, 100.0))

    # ------------------------------------------------------------------
    # Occlusion heuristic
    # ------------------------------------------------------------------
    @staticmethod
    def _is_occluded(crop: np.ndarray, gray: np.ndarray) -> bool:
        """Heuristic: heavy occlusion degrades local contrast on the face."""
        try:
            h, w = gray.shape
            if h < 16 or w < 16:
                return False
            cx, cy = w // 2, h // 2
            region = gray[cy - h // 4 : cy + h // 4, cx - w // 4 : cx + w // 4]
            if region.size == 0:
                return False
            contrast = float(region.std())
            # A face without occlusion normally has meaningful texture
            if contrast < 8.0 and gray.std() < 10.0:
                return True
            # Mask-like occlusion leaves a near-uniform bright region
            dark_ratio = float(np.mean(gray < 30))
            return dark_ratio > 0.85
        except Exception:  # pragma: no cover
            return False

    # ------------------------------------------------------------------
    # Eye-openness heuristic
    # ------------------------------------------------------------------
    @staticmethod
    def _eyes_open_score(crop: np.ndarray, detection: FaceDetection) -> float:
        """
        Gradient energy inside small windows centered on the two eye
        landmarks. An open eye contains iris/pupil/lash edges (high
        gradient), a closed eye is a near-uniform skin+lash band (low
        gradient). Returns the mean gradient magnitude across both eyes
        (0 = certainly closed, >= EYE_OPENNESS_MAX = clearly open).
        """
        kps = detection.landmarks.to_numpy()
        if kps.shape != (5, 2) or not np.isfinite(kps).all() or kps[2].sum() == 0:
            return EYE_OPENNESS_MAX
        if crop.ndim != 3 or crop.shape[0] < 24 or crop.shape[1] < 24:
            return EYE_OPENNESS_MAX
        h, w = crop.shape[:2]

        # Landmarks are in full-image coords; bring them into crop coords
        origin = np.array([detection.box.x, detection.box.y], dtype=np.float64)
        rel = kps[:2] - origin  # left_eye, right_eye
        rel = np.clip(rel, 0, np.array([w - 1, h - 1]))

        # Window sized relative to the face; clamped to the crop
        win = max(10, int(detection.box.min_edge * 0.22))
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        grad = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        grad = cv2.addWeighted(cv2.convertScaleAbs(grad), 1, 0, 0, 0)

        energies = []
        for cx, cy in rel:
            x1 = int(max(0, cx - win // 2)); x2 = int(min(w, cx + win // 2))
            y1 = int(max(0, cy - win // 2)); y2 = int(min(h, cy + win // 2))
            patch = grad[y1:y2, x1:x2]
            if patch.size == 0:
                continue
            energies.append(float(np.mean(patch)))

        if not energies:
            return EYE_OPENNESS_MAX
        return float(np.mean(energies))

    # ------------------------------------------------------------------
    # Convenience
    # ------------------------------------------------------------------
    def assess_batch(
        self,
        image: np.ndarray,
        detections: list,
        aligned_faces: Optional[list] = None,
        transforms: Optional[list] = None,
    ) -> list:
        """Assess a batch of detections; returns FaceQuality list aligned by index."""
        results = []
        for i, det in enumerate(detections):
            aligned = None
            transform = None
            if aligned_faces is not None and i < len(aligned_faces) and aligned_faces[i] is not None:
                aligned = aligned_faces[i]
            if transforms is not None and i < len(transforms):
                transform = transforms[i]
            results.append(self.assess(image, det, aligned, transform))
        self._flag_overlaps(detections, results)
        return results

    # ------------------------------------------------------------------
    # Multi-face overlap flagging
    # ------------------------------------------------------------------
    @staticmethod
    def _flag_overlaps(detections: list, qualities: list) -> None:
        """Mark faces whose boxes overlap another detection beyond the IoU gate."""
        n = len(detections)
        if n < 2:
            return
        boxes = [d.box for d in detections]
        for i in range(n):
            for j in range(i + 1, n):
                overlap = iou(boxes[i], boxes[j])
                if overlap >= OVERLAP_IOU_THRESHOLD:
                    qualities[i].is_overlapping = True
                    qualities[j].is_overlapping = True
