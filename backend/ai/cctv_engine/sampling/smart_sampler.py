"""
Smart frame sampler - selects a small, information-dense subset of frames
from a video instead of decoding every frame.

Selection criteria
------------------
* scene-change frames  - histogram shift above a threshold (new shot)
* motion frames        - normalized frame-difference above a threshold
* key frames           - uniform temporal anchors so long quiet segments
                         are still represented
* configurable rate    - at most one candidate every `sampling_interval` s

The sampler is stateless and testable: it consumes an iterator of frames
yielded by the caller and returns metadata only (no detection).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, List, Optional, Tuple

import cv2
import numpy as np

from backend.ai.cctv_engine.constants import (
    MOTION_THRESHOLD_DEFAULT,
    SCENE_CHANGE_THRESHOLD_DEFAULT,
)
from backend.utils.logger import logger


@dataclass
class SampleFrame:
    """One selected frame with its sampling signals."""
    frame_number: int
    timestamp: float
    is_scene_change: bool
    motion_score: float

    def to_dict(self) -> dict:
        return {
            "frame_number": self.frame_number,
            "timestamp": self.timestamp,
            "is_scene_change": self.is_scene_change,
            "motion_score": round(self.motion_score, 4),
        }


class SmartFrameSampler:
    """Frame selection based on scene change + motion + temporal anchors."""

    def __init__(
        self,
        sampling_interval: float = 0.5,
        scene_change_threshold: float = 0.35,
        motion_threshold: float = 0.08,
        keyframe_gap: int = 10,          # max sampled frames between anchors
    ):
        if sampling_interval <= 0:
            raise ValueError("sampling_interval must be > 0")
        self.sampling_interval = float(sampling_interval)
        self.scene_change_threshold = float(scene_change_threshold)
        self.motion_threshold = float(motion_threshold)
        self.keyframe_gap = max(1, int(keyframe_gap))

    # ------------------------------------------------------------------
    @staticmethod
    def _histogram(image: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return cv2.calcHist([gray], [0], None, [64], [0, 256]).astype(np.float32)

    @staticmethod
    def _normalized_diff(a: np.ndarray, b: np.ndarray) -> float:
        """Mean absolute difference normalized to 0-1 over 255."""
        if a.shape != b.shape:
            return 1.0
        return float(
            np.mean(np.abs(a.astype(np.int16) - b.astype(np.int16))) / 255.0
        )

    @staticmethod
    def _histogram_distance(h1: np.ndarray, h2: np.ndarray) -> float:
        """Normalized histogram intersection distance in [0, 1]."""
        if h1.shape != h2.shape:
            return 1.0
        inter = np.minimum(h1, h2).sum()
        denom = max(float(h1.sum()), 1.0)
        return 1.0 - (inter / denom)

    # ------------------------------------------------------------------
    def select(
        self,
        frames: Iterator[Tuple[int, float, np.ndarray]],
        total_frames: int = 0,
    ) -> List[SampleFrame]:
        """Consume `(frame_number, timestamp_seconds, bgr_image)` tuples."""
        selected: List[SampleFrame] = []
        prev_gray: Optional[np.ndarray] = None
        prev_hist: Optional[np.ndarray] = None
        last_keyframe: int = -self.keyframe_gap

        for frame_number, timestamp, image in frames:
            if image is None:
                continue
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
            hist = self._histogram(image)

            motion = 0.0
            if prev_gray is not None:
                motion = self._normalized_diff(prev_gray, gray)
            scene = (
                self._histogram_distance(prev_hist, hist)
                if prev_hist is not None else 0.0
            )

            force_scene = prev_hist is not None and scene >= self.scene_change_threshold
            high_motion = motion >= self.motion_threshold
            gap_anchor = (frame_number - last_keyframe) >= self.keyframe_gap

            if force_scene or high_motion or gap_anchor:
                selected.append(
                    SampleFrame(
                        frame_number=frame_number,
                        timestamp=timestamp,
                        is_scene_change=bool(force_scene),
                        motion_score=round(float(motion), 4),
                    )
                )
                if force_scene or gap_anchor:
                    last_keyframe = frame_number

            prev_gray = gray
            prev_hist = hist

        if not selected and total_frames > 0:
            logger.warning(
                "Sampler selected 0 frames for %d-frame video; keeping frame 0",
                total_frames,
            )
            selected.append(
                SampleFrame(frame_number=0, timestamp=0.0,
                            is_scene_change=False, motion_score=0.0)
            )
        return selected

    # ------------------------------------------------------------------
    def frame_step(self, fps: float) -> int:
        """Frames to advance per candidate evaluation for the target interval."""
        if fps <= 0:
            return 1
        return max(1, int(round(fps * self.sampling_interval)))