"""
ByteTrack tracker - online multi-object tracking by associating detection
boxes across frames with Kalman-filter predictions and two-stage
Hungarian matching (high-score then low-score detections).

The implementation follows the ByteTrack paper (Zhang et al. 2022):
every detection is exploited - low-score detections are reused to
recover tracks through occlusion/temporary disappearance - and tracks
are confirmed only after a few hits, terminated after `max_missed`
frames without a match.

Detections are face boxes by default (a person's face is the stable,
identifiable proxy in CCTV footage); a future YOLO person detector can
feed the same tracker through the DetectionProvider interface.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import linear_sum_assignment

from backend.ai.cctv_engine.constants import (
    TRACK_ASSOC_GATE_1,
    TRACK_ASSOC_GATE_2,
    TRACK_IOU_THRESHOLD_DEFAULT,
    TRACK_MAX_MISSED_DEFAULT,
    TRACK_MIN_HITS,
)


# ----------------------------------------------------------------------
# Kalman filter (standard 8-dim constant-velocity box model)
# ----------------------------------------------------------------------
class KalmanBoxFilter:
    """Linear Kalman filter for [cx, cy, aspect, height, vx, vy, va, vh]."""

    def __init__(self) -> None:
        self._dt = 1.0
        # state transition
        self._F = np.eye(8, dtype=np.float64)
        for i in range(4):
            self._F[i, i + 4] = self._dt
        # measurement: cx, cy, aspect, height
        self._H = np.zeros((4, 8), dtype=np.float64)
        for i in range(4):
            self._H[i, i] = 1.0
        self._R = np.eye(4, dtype=np.float64) * 0.1
        self._P = np.eye(8, dtype=np.float64) * 10.0
        self._Q = np.eye(8, dtype=np.float64)
        self._Q[4:, 4:] *= 0.01

    def initiate(self, measurement: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        mean = np.zeros(8, dtype=np.float64)
        mean[:4] = measurement
        return mean, self._P.copy()

    def predict(self, mean: np.ndarray, covariance: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        mean = self._F @ mean
        covariance = self._F @ covariance @ self._F.T + self._Q
        return mean, covariance

    def update(self, mean: np.ndarray, covariance: np.ndarray, measurement: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        innovation = measurement - self._H @ mean
        s = self._H @ covariance @ self._H.T + self._R
        k = covariance @ self._H.T @ np.linalg.inv(s)
        mean = mean + k @ innovation
        covariance = (np.eye(8) - k @ self._H) @ covariance
        return mean, covariance


# ----------------------------------------------------------------------
# Track state
# ----------------------------------------------------------------------
def _to_xyah(box_xyxy: Sequence[float]) -> np.ndarray:
    x1, y1, x2, y2 = map(float, box_xyxy)
    w = max(x2 - x1, 1.0)
    h = max(y2 - y1, 1.0)
    return np.array([x1 + w / 2.0, y1 + h / 2.0, w / h, h], dtype=np.float64)


def _to_xyxy(xyah: np.ndarray) -> np.ndarray:
    cx, cy, aspect, h = xyah[:4]
    w = max(h * aspect, 1.0)
    return np.array([cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0], dtype=np.float64)


def iou_xyxy(a: np.ndarray, b: np.ndarray) -> float:
    x1 = max(a[0], b[0]); y1 = max(a[1], b[1])
    x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(a[2] - a[0], 0.0) * max(a[3] - a[1], 0.0)
    area_b = max(b[2] - b[0], 0.0) * max(b[3] - b[1], 0.0)
    union = area_a + area_b - inter
    return float(inter / union) if union > 0 else 0.0


@dataclass
class TrackObservation:
    """A single frame-level observation of a track (stored for timeline)."""
    frame_number: int
    timestamp: float
    box_xyxy: List[float]
    confidence: float


class STrack:
    """One tracked object (person/face) with Kalman state + history."""

    _next_id = 1
    _kf = KalmanBoxFilter()

    def __init__(self, box_xyxy: Sequence[float], score: float, max_missed: int = 30):
        self.track_id = STrack._next_id
        STrack._next_id += 1
        self.mean, self.covariance = STrack._kf.initiate(_to_xyah(box_xyxy))
        self.score = float(score)
        self.hits = 1
        self.age = 0
        self.time_since_update = 0
        self.max_missed = int(max_missed)
        self.observations: List[TrackObservation] = []

    # -- state helpers --------------------------------------------------
    @property
    def is_confirmed(self) -> bool:
        return self.hits >= TRACK_MIN_HITS

    def predict(self) -> None:
        self.mean, self.covariance = STrack._kf.predict(self.mean, self.covariance)
        self.age += 1
        self.time_since_update += 1

    def update(self, box_xyxy: Sequence[float], score: float,
               frame_number: int, timestamp: float) -> None:
        self.mean, self.covariance = STrack._kf.update(
            self.mean, self.covariance, _to_xyah(box_xyxy)
        )
        self.score = float(score)
        self.hits += 1
        self.time_since_update = 0
        self.observations.append(
            TrackObservation(
                frame_number=int(frame_number),
                timestamp=float(timestamp),
                box_xyxy=[float(v) for v in box_xyxy],
                confidence=float(score),
            )
        )

    def mark_created(self, frame_number: int, timestamp: float) -> None:
        """Record the first sighting of a brand-new track (no hit added)."""
        self.observations.append(
            TrackObservation(
                frame_number=int(frame_number),
                timestamp=float(timestamp),
                box_xyxy=self.current_box().tolist(),
                confidence=self.score,
            )
        )

    def mark_missed(self) -> None:
        self.time_since_update += 1

    @property
    def is_lost(self) -> bool:
        return self.time_since_update > self.max_missed

    def current_box(self) -> np.ndarray:
        return _to_xyxy(self.mean)

    def last_box(self) -> Optional[np.ndarray]:
        if not self.observations:
            return self.current_box()
        return np.asarray(self.observations[-1].box_xyxy, dtype=np.float64)

    # -- timeline -------------------------------------------------------
    @property
    def first_seen(self) -> float:
        return self.observations[0].timestamp if self.observations else 0.0

    @property
    def last_seen(self) -> float:
        return self.observations[-1].timestamp if self.observations else 0.0

    @property
    def frames_count(self) -> int:
        return len(self.observations)

    @property
    def movement_points(self) -> List[dict]:
        """Center-path timeline: [{frame, t, x, y}] per observation."""
        points = []
        for obs in self.observations:
            cx = (obs.box_xyxy[0] + obs.box_xyxy[2]) / 2.0
            cy = (obs.box_xyxy[1] + obs.box_xyxy[3]) / 2.0
            points.append(
                {
                    "frame": obs.frame_number,
                    "t": round(obs.timestamp, 3),
                    "x": round(cx, 1),
                    "y": round(cy, 1),
                }
            )
        return points


# ----------------------------------------------------------------------
# Tracker
# ----------------------------------------------------------------------
class ByteTrackTracker:
    """Online tracker following the ByteTrack association scheme."""

    def __init__(
        self,
        max_missed: int = TRACK_MAX_MISSED_DEFAULT,
        iou_threshold: float = TRACK_IOU_THRESHOLD_DEFAULT,
        low_score_threshold: float = 0.1,
        gate_1: float = TRACK_ASSOC_GATE_1,
        gate_2: float = TRACK_ASSOC_GATE_2,
    ):
        self.max_missed = int(max_missed)
        self.iou_threshold = float(iou_threshold)
        self.low_score_threshold = float(low_score_threshold)
        self.gate_1 = float(gate_1)
        self.gate_2 = float(gate_2)
        self.tracks: List[STrack] = []

    # ------------------------------------------------------------------
    def reset(self) -> None:
        self.tracks = []

    @property
    def active_tracks(self) -> List[STrack]:
        return [t for t in self.tracks if t.is_confirmed and not t.is_lost]

    # ------------------------------------------------------------------
    def update(
        self,
        detections: Sequence[dict],
        frame_number: int,
        timestamp: float,
    ) -> List[STrack]:
        """
        Advance the tracker by one frame.

        detections: [{"box": [x1,y1,x2,y2], "confidence": float}]
        Returns the confirmed tracks active in this frame (after matching).
        """
        # 1) predict all tracks
        for track in self.tracks:
            track.predict()

        # split detections by score (ByteTrack: high vs low)
        high: List[dict] = []
        low: List[dict] = []
        for det in detections:
            (high if det["confidence"] >= self.low_score_threshold else low).append(det)

        # 2a) first stage: high-score detections vs all tracks
        det_ids, track_idx = self._associate(self.tracks, high, gate=self.gate_1)
        used_high: set = set()
        matched_tracks: set = set()
        for row, col in track_idx.items():
            det = high[col]
            self.tracks[row].update(
                det["box"], det["confidence"], frame_number, timestamp
            )
            matched_tracks.add(row)
            used_high.add(col)

        # 2b) second stage: low-score + unmatched-high detections against
        #     the remaining tracks (revives tracks through occlusion)
        remaining = [i for i in range(len(self.tracks)) if i not in matched_tracks]
        unmatched_high = [i for i in range(len(high)) if i not in used_high]
        still_unmatched_high = unmatched_high
        if remaining and (unmatched_high or low):
            second_pool = [high[i] for i in unmatched_high] + low
            _, pool_map = self._associate(
                [self.tracks[i] for i in remaining], second_pool, gate=self.gate_2
            )
            consumed_high: set = set()
            for j, row in enumerate(remaining):
                col = pool_map.get(j)
                if col is None:
                    continue
                det = second_pool[col]
                self.tracks[row].update(
                    det["box"], det["confidence"], frame_number, timestamp
                )
                matched_tracks.add(row)
                if col < len(unmatched_high):
                    consumed_high.add(unmatched_high[col])
            still_unmatched_high = [
                i for i in unmatched_high if i not in consumed_high
            ]

        # 3) create new tracks from unmatched high-score detections
        for i in still_unmatched_high:
            det = high[i]
            track = STrack(det["box"], det["confidence"], max_missed=self.max_missed)
            track.mark_created(frame_number, timestamp)
            self.tracks.append(track)

        # 4) mark missed + terminate lost tracks
        for i in range(len(self.tracks)):
            if i not in matched_tracks:
                self.tracks[i].mark_missed()
        self.tracks = [t for t in self.tracks if not t.is_lost]

        # 5) confirmed tracks present this frame
        return [t for t in self.tracks if t.is_confirmed]

    # ------------------------------------------------------------------
    def _associate(
        self,
        tracks: List[STrack],
        detections: Sequence[dict],
        gate: float,
    ) -> Tuple[dict, dict]:
        """Hungarian association between tracks and detections by IoU."""
        if not tracks or not detections:
            return {}, {}
        cost = np.zeros((len(tracks), len(detections)), dtype=np.float64)
        for i, track in enumerate(tracks):
            predicted = track.current_box()
            for j, det in enumerate(detections):
                cost[i, j] = 1.0 - iou_xyxy(
                    predicted, np.asarray(det["box"], dtype=np.float64)
                )
        rows, cols = linear_sum_assignment(cost)
        det_ids: dict = {}
        track_idx: dict = {}
        for row, col in zip(rows, cols):
            if 1.0 - cost[row, col] < gate:
                continue
            det_ids[col] = row
            track_idx[row] = col
        return det_ids, track_idx