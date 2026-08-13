"""
FrameProcessor - the per-camera AI pipeline.

Orchestrates one inference tick of the live pipeline by reusing the
Sprint 3 FaceService and the Sprint 4 ByteTrack tracker:

    preprocess -> detect -> quality gate -> track ->
    best-face selection -> ArcFace embedding -> database search ->
    temporal aggregation -> alert engine -> websocket -> annotated frame

Heavy inference only runs on the worker's cadence
(LIVE_INFERENCE_INTERVAL), never on every captured frame.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import cv2
import numpy as np
from sqlalchemy.orm import Session

from backend.ai.cctv_engine.tracking.bytetrack import ByteTrackTracker, STrack
from backend.ai.face_engine.models.schemas import FaceEmbedding
from backend.config.config import settings
from backend.live_camera.alerts.alert_engine import AlertEngine
from backend.live_camera.matching.matcher import LiveMatcher, MatchCandidate
from backend.live_camera.matching.temporal_aggregator import (
    TemporalAggregator,
    TrackObservation,
)
from backend.live_camera.preprocessing.frame_preprocessor import FramePreprocessor
from backend.live_camera.utils.live_paths import (
    save_face_snapshot,
    static_face_url,
)
from backend.live_camera.websocket.ws_manager import WebSocketManager
from backend.repositories.activity_repository import ActivityRepository
from backend.repositories.live_repository import (
    AlertRepository,
    LiveEmbeddingRepository,
    LiveFaceRepository,
    LiveMatchRepository,
    LiveTrackRepository,
)
from backend.utils.logger import logger


@dataclass
class BestFace:
    """Highest-quality face observed so far for one track."""
    frame_number: int
    timestamp: float
    box_xyxy: List[float]
    confidence: float
    quality_score: float
    aligned: np.ndarray
    raw_crop: np.ndarray


@dataclass
class TrackView:
    """Serializable track state broadcast to subscribers."""
    track_id: int
    box: List[float]
    confidence: float
    quality_score: float
    potential_match: bool = False
    match_name: Optional[str] = None
    match_similarity: Optional[float] = None
    confidence_band: Optional[str] = None


@dataclass
class ProcessResult:
    frame_number: int
    timestamp: float
    faces: int
    tracks: List[TrackView]
    processed_ms: float


class FrameProcessor:
    """Stateful per-camera processing pipeline (one instance per worker)."""

    def __init__(
        self,
        db: Session,
        camera_id: int,
        session_id: int,
        face_service,
        ws_manager: WebSocketManager,
        preprocessor: Optional[FramePreprocessor] = None,
    ):
        self.db = db
        self.camera_id = camera_id
        self.session_id = session_id
        self.face_service = face_service
        self.ws = ws_manager

        self.preprocessor = preprocessor or FramePreprocessor()
        self.tracker = ByteTrackTracker(
            max_missed=settings.LIVE_TRACK_MAX_MISSED,
            iou_threshold=settings.LIVE_TRACK_IOU_THRESHOLD,
        )
        self.matcher = LiveMatcher()
        self.aggregator = TemporalAggregator()
        self.alert_engine = AlertEngine(
            AlertRepository(db), ActivityRepository(db)
        )

        self.track_repo = LiveTrackRepository(db)
        self.face_repo = LiveFaceRepository(db)
        self.embedding_repo = LiveEmbeddingRepository(db)
        self.match_repo = LiveMatchRepository(db)

        self.best_faces: Dict[int, BestFace] = {}
        self.track_pk_map: Dict[int, int] = {}
        self.embed_state: Dict[int, dict] = {}
        self.frame_number = 0
        self.latest_annotated: Optional[np.ndarray] = None
        self._scale = (1.0, 1.0)

        self.detection_count = 0
        self.face_count = 0
        self.match_count = 0
        self.alert_count = 0

    # ------------------------------------------------------------------
    def process(self, frame: np.ndarray, timestamp: float) -> ProcessResult:
        """Run one inference tick over the newest frame."""
        start = time.time()
        self.frame_number += 1
        proc_frame = self.preprocessor.process(frame)
        h, w = frame.shape[:2]
        ph, pw = proc_frame.shape[:2]
        self._scale = (w / float(pw), h / float(ph))

        detections = self._detect_with_quality(proc_frame)
        self.detection_count += len(detections)

        dets_for_tracker = [
            {"box": [float(v) for v in d.box_xyxy], "confidence": d.confidence}
            for d in detections
        ]
        confirmed = self.tracker.update(
            dets_for_tracker, self.frame_number, timestamp
        )
        self._update_best_faces(confirmed, detections)
        self._maybe_embed(confirmed, timestamp)

        views = self._track_views(confirmed)
        self.latest_annotated = self._annotate(frame, views)

        elapsed_ms = (time.time() - start) * 1000.0
        result = ProcessResult(
            frame_number=self.frame_number,
            timestamp=timestamp,
            faces=len(detections),
            tracks=views,
            processed_ms=round(elapsed_ms, 2),
        )
        self._publish_stats(result)
        return result

    # ------------------------------------------------------------------
    def _detect_with_quality(self, frame: np.ndarray) -> List[dict]:
        """Reuse Sprint 3 FaceService: detect -> align -> quality gate."""
        try:
            detections = self.face_service.detect_faces(frame)
            if not detections:
                return []
            aligned = self.face_service.align_faces(frame, detections)
            qualities = self.face_service.assess_quality_batch(frame, detections, aligned)
        except Exception as exc:
            logger.warning("live.process | detect failed: %s", exc)
            return []

        kept = []
        for det, al, quality in zip(detections, aligned, qualities):
            if quality.is_tiny or quality.score < settings.LIVE_FACE_QUALITY_MIN:
                continue
            if det.confidence < settings.LIVE_FACE_CONFIDENCE_MIN:
                continue
            kept.append({
                "box_xyxy": det.box.to_xyxy(),
                "confidence": det.confidence,
                "quality_score": quality.score,
                "aligned": al.image,
            })
        return kept

    # ------------------------------------------------------------------
    def _update_best_faces(self, confirmed: List[STrack],
                           detections: List[dict]) -> None:
        for track in confirmed:
            if not track.observations:
                continue
            obs = track.observations[-1]
            best = None
            for det in detections:
                if self._iou(det["box_xyxy"], obs.box_xyxy) < 0.3:
                    continue
                if best is None or det["quality_score"] > best["quality_score"]:
                    best = det
            if best is None:
                continue
            current = self.best_faces.get(track.track_id)
            if current is None or best["quality_score"] > current.quality_score:
                self.best_faces[track.track_id] = BestFace(
                    frame_number=obs.frame_number,
                    timestamp=obs.timestamp,
                    box_xyxy=[float(v) for v in best["box_xyxy"]],
                    confidence=best["confidence"],
                    quality_score=best["quality_score"],
                    aligned=best["aligned"],
                    raw_crop=best["aligned"],
                )

    # ------------------------------------------------------------------
    def _maybe_embed(self, confirmed: List[STrack], timestamp: float) -> None:
        for track in confirmed:
            best = self.best_faces.get(track.track_id)
            if best is None:
                continue
            state = self.embed_state.get(track.track_id, {})
            last_quality = state.get("quality", -1.0)
            last_embed = state.get("ts", 0.0)
            quality_delta = best.quality_score - last_quality
            cooldown_ok = (time.time() - last_embed) >= settings.LIVE_EMBED_COOLDOWN
            if state and quality_delta < settings.LIVE_EMBED_QUALITY_DELTA:
                continue
            if not cooldown_ok:
                continue
            try:
                embedding = self.face_service.generate_embedding(best.aligned)
            except Exception as exc:
                logger.warning("live.embed | track=%d failed: %s", track.track_id, exc)
                continue
            self.embed_state[track.track_id] = {
                "quality": best.quality_score,
                "ts": time.time(),
            }
            self._persist_embedding(track, best, embedding, timestamp)

    # ------------------------------------------------------------------
    def _persist_embedding(self, track: STrack, best: BestFace,
                           embedding: FaceEmbedding, timestamp: float) -> None:
        track_pk = self.track_pk_map.get(track.track_id)
        if track_pk is None:
            row = self.track_repo.create_track(
                self.camera_id, self.session_id, track.track_id, timestamp
            )
            self.track_pk_map[track.track_id] = row.id
            track_pk = row.id
        else:
            row = self.track_repo.get_by_id(track_pk)
            if row is not None:
                row.observations = track.frames_count
                row.last_seen = timestamp
                self.db.commit()

        snapshot_path = None
        if settings.LIVE_STORE_SNAPSHOTS:
            snapshot_path = save_face_snapshot(
                self.camera_id, self.session_id, track.track_id,
                best.frame_number, best.raw_crop,
            )
        face = self.face_repo.create_face(
            track_pk=track_pk,
            frame_number=best.frame_number,
            timestamp=best.timestamp,
            quality_score=best.quality_score,
            confidence=best.confidence,
            image_path=snapshot_path,
            box=json.dumps(best.box_xyxy),
        )
        embedding_row = self.embedding_repo.create_embedding(
            face.id, embedding.vector, embedding.model_name
        )
        self.face_count += 1

        outcome = self.matcher.search(embedding.vector, top_k=3)
        self._store_matches(face.id, track.track_id, outcome.candidates)
        self._observe_and_alert(track_pk, track, face, outcome, embedding_row.id)

    # ------------------------------------------------------------------
    def _store_matches(self, face_id: int, track_id: int,
                       candidates: List[MatchCandidate]) -> None:
        for candidate in candidates:
            if candidate.confidence_band == "NO_MATCH":
                continue
            self.match_repo.create_match(face_id, candidate.to_dict())
            self.match_count += 1
            self.ws.broadcast(self.camera_id, {
                "type": "match",
                "camera_id": self.camera_id,
                "track_id": track_id,
                "matched_person_id": candidate.matched_person_id,
                "matched_source": candidate.matched_source,
                "matched_name": candidate.matched_name,
                "similarity_score": round(candidate.similarity_score, 4),
                "confidence_band": candidate.confidence_band,
                "timestamp": time.time(),
            })

    # ------------------------------------------------------------------
    def _observe_and_alert(self, track_pk: int, track: STrack, face,
                           outcome, embedding_id: int) -> None:
        if not outcome.candidates:
            return
        top = outcome.candidates[0]
        if top.confidence_band == "NO_MATCH":
            return
        self.aggregator.observe(track.track_id, TrackObservation(
            face_id=face.id,
            timestamp=face.timestamp,
            similarity_score=top.similarity_score,
            matched_person_id=top.matched_person_id,
            matched_source=top.matched_source,
            matched_name=top.matched_name,
            confidence_band=top.confidence_band,
        ))
        identity = self.aggregator.stable_candidate(track.track_id)
        if identity is None:
            return
        snapshot_path = face.image_path
        alert = self.alert_engine.maybe_create_alert(
            camera_id=self.camera_id,
            track_pk=track_pk,
            identity=identity,
            snapshot_path=snapshot_path,
        )
        if alert is not None:
            self.alert_count += 1
            self.ws.broadcast(self.camera_id, {
                "type": "alert",
                "camera_id": self.camera_id,
                "alert": self._alert_payload(alert),
            })

    @staticmethod
    def _alert_payload(alert) -> dict:
        return {
            "id": alert.id,
            "camera_id": alert.camera_id,
            "track_id": alert.track_id,
            "matched_person_id": alert.matched_person_id,
            "matched_source": alert.matched_source,
            "matched_name": alert.matched_name,
            "similarity_score": alert.similarity_score,
            "confidence_band": alert.confidence_band,
            "observation_count": alert.observation_count,
            "snapshot_url": static_face_url(alert.snapshot_path),
            "status": alert.status,
            "created_at": alert.created_at,
        }

    # ------------------------------------------------------------------
    def _track_views(self, confirmed: List[STrack]) -> List[TrackView]:
        views = []
        for track in confirmed:
            if not track.observations:
                continue
            box = track.observations[-1].box_xyxy
            best = self.best_faces.get(track.track_id)
            identity = self.aggregator.stable_candidate(track.track_id)
            view = TrackView(
                track_id=track.track_id,
                box=[float(v) for v in box],
                confidence=round(float(track.score), 3),
                quality_score=round(best.quality_score, 1) if best else 0.0,
            )
            if identity is not None:
                view.potential_match = True
                view.match_name = identity.matched_name
                view.match_similarity = round(identity.stable_score, 4)
                view.confidence_band = self.alert_engine._band(identity)
            views.append(view)
        return views

    def _annotate(self, frame: np.ndarray, views: List[TrackView]) -> np.ndarray:
        if not settings.LIVE_ANNOTATE_VIDEO:
            return frame
        out = frame.copy()
        sx, sy = self._scale
        for view in views:
            x1, y1, x2, y2 = view.box
            x1, x2 = x1 * sx, x2 * sx
            y1, y2 = y1 * sy, y2 * sy
            color = (0, 200, 255) if view.potential_match else (0, 255, 0)
            cv2.rectangle(out, (int(x1), int(y1)), (int(x2), int(y2)),
                          color, 2)
            label = f"T{view.track_id} Q{view.quality_score:.0f}"
            if view.potential_match:
                label = f"T{view.track_id} ! {view.match_similarity:.2f}"
            cv2.putText(out, label, (int(x1), max(int(y1) - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
        return out

    # ------------------------------------------------------------------
    def _publish_stats(self, result: ProcessResult) -> None:
        payload = {
            "type": "frame_stats",
            "camera_id": self.camera_id,
            "session_id": self.session_id,
            "frame_number": result.frame_number,
            "timestamp": result.timestamp,
            "faces": result.faces,
            "tracks": [self._view_payload(v) for v in result.tracks],
            "processed_ms": result.processed_ms,
        }
        self.ws.broadcast(self.camera_id, payload)

    @staticmethod
    def _view_payload(view: TrackView) -> dict:
        return {
            "track_id": view.track_id,
            "box": view.box,
            "confidence": view.confidence,
            "quality_score": view.quality_score,
            "potential_match": view.potential_match,
            "match_name": view.match_name,
            "match_similarity": view.match_similarity,
            "confidence_band": view.confidence_band,
        }

    # ------------------------------------------------------------------
    def shutdown(self, timestamp: float) -> None:
        """End in-memory tracks and close out DB rows for the session."""
        self.aggregator.reset()
        self.best_faces.clear()
        for track_id, track_pk in list(self.track_pk_map.items()):
            self.track_repo.end_track(track_pk, timestamp)

    @staticmethod
    def _iou(a: List[float], b: List[float]) -> float:
        x1 = max(a[0], b[0]); y1 = max(a[1], b[1])
        x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area_a = max(a[2] - a[0], 0.0) * max(a[3] - a[1], 0.0)
        area_b = max(b[2] - b[0], 0.0) * max(b[3] - b[1], 0.0)
        union = max(area_a + area_b - inter, 1e-6)
        return inter / union