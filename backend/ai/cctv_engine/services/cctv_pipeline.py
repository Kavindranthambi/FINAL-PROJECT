"""
CCTVPipeline - orchestrates the Historical CCTV processing pipeline.

Pipeline stages
---------------
1.  probe      - ffprobe/OpenCV metadata (fps, duration, codec, resolution)
2.  sample     - SmartFrameSampler (scene change + motion + temporal anchors)
3.  detect     - Sprint 3 FaceService: RetinaFace detection per sampled frame
4.  quality    - Sprint 3 quality assessor (blur / brightness / pose / size);
                 detections below CCTV_FACE_QUALITY_MIN are dropped
5.  track      - ByteTrack across sampled frames (face box = person proxy)
6.  select     - best-quality face snapshot per tracked person
7.  embed      - Sprint 3 ArcFace embedding for each kept face
8.  persist    - videos / frames / tracked_persons / historical_faces /
                 historical_embeddings

Every stage reports progress and honours cooperative cancel/pause flags
so the async task manager can control a running job.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Callable, Iterator, List, Optional, Tuple

import cv2
import numpy as np
from sqlalchemy.orm import Session

from backend.ai.cctv_engine.constants import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PROCESSING,
)
from backend.ai.cctv_engine.probe.video_probe import probe_video
from backend.ai.cctv_engine.sampling.smart_sampler import (
    SampleFrame,
    SmartFrameSampler,
)
from backend.ai.cctv_engine.tracking.bytetrack import ByteTrackTracker, STrack
from backend.ai.cctv_engine.utils.video_utils import (
    frame_paths,
    open_video,
    save_jpg,
)
from backend.repositories.cctv_repository import CCTVRepository
from backend.utils.logger import logger


ProgressCallback = Callable[[str, float], None]


@dataclass
class PipelineControl:
    """Cooperative control flags shared with the async task runner."""
    cancel_requested: bool = False
    paused: bool = False

    def checkpoint(self) -> None:
        """Raise when the job was cancelled; block while paused."""
        while self.paused:
            time.sleep(0.5)
            if self.cancel_requested:
                break
        if self.cancel_requested:
            raise RuntimeError("Processing cancelled by operator")


@dataclass
class PipelineReport:
    """Summary returned after a processing run."""
    video_id: int
    frames_selected: int = 0
    frames_with_faces: int = 0
    detections_total: int = 0
    tracks_found: int = 0
    faces_saved: int = 0
    embeddings_generated: int = 0
    elapsed_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "video_id": self.video_id,
            "frames_selected": self.frames_selected,
            "frames_with_faces": self.frames_with_faces,
            "detections_total": self.detections_total,
            "tracks_found": self.tracks_found,
            "faces_saved": self.faces_saved,
            "embeddings_generated": self.embeddings_generated,
            "elapsed_ms": round(self.elapsed_ms, 2),
        }


class CCTVPipeline:
    """Runs the full historical CCTV face-analytics pipeline on one video."""

    def __init__(
        self,
        db: Session,
        face_service=None,          # Sprint 3 FaceService facade
        sampler: Optional[SmartFrameSampler] = None,
        tracker: Optional[ByteTrackTracker] = None,
        control: Optional[PipelineControl] = None,
    ):
        self.db = db
        self.repo = CCTVRepository(db)
        self.face_service = face_service
        self.sampler = sampler or SmartFrameSampler()
        self.tracker = tracker or ByteTrackTracker()
        self.control = control or PipelineControl()

    # ------------------------------------------------------------------
    def process(
        self,
        video_id: int,
        progress: Optional[ProgressCallback] = None,
    ) -> PipelineReport:
        """Run the pipeline over an existing video record."""
        from backend.ai.face_engine.utils.timing import Timer

        video = self.repo.get_video(video_id)
        if not video:
            raise FileNotFoundError(f"Video record {video_id} not found")

        timer = Timer().start()
        report = PipelineReport(video_id=video_id)
        self.repo.update_processing(video_id, "processing", progress=2.0)
        self._emit(progress, "probe", 5)

        # ---- stage 1: probe ------------------------------------------------
        metadata = probe_video(video.file_path, video.file_size)
        if not metadata.is_readable():
            self.repo.update_processing(
                video_id, STATUS_FAILED, error="Video could not be decoded"
            )
            raise ValueError(f"Video {video.file_path} could not be decoded")

        self.repo.set_video_probe(video_id, metadata.to_dict())
        self._emit(progress, "probe", 10)
        self.control.checkpoint()

        fps = metadata.fps or 25.0
        step = self.sampler.frame_step(fps)

        # ---- stage 2: smart sampling -----------------------------------------
        self._emit(progress, "sample", 15)
        cap = open_video(video.file_path)
        if cap is None:
            self.repo.update_processing(
                video_id, STATUS_FAILED, error="Video could not be opened with OpenCV"
            )
            raise ValueError("Video could not be opened with OpenCV")
        try:
            frames_selected = self.sampler.select(
                self._frame_generator(cap, step, fps),
                total_frames=max(metadata.frame_count, 1),
            )
        finally:
            cap.release()
        report.frames_selected = len(frames_selected)
        self._emit(progress, "sample", 20)
        self.control.checkpoint()

        # ---- stage 3+4: detect + quality per selected frame ------------------
        self._emit(progress, "detect", 25)
        detections_per_frame: List[DetectionFrame] = []
        frame_dir, face_dir = frame_paths(video_id)
        total_detections = 0
        frames_with_faces = 0
        total = max(len(frames_selected), 1)
        for idx, frame_rec in enumerate(frames_selected):
            self.control.checkpoint()
            frame = self._read_frame(video.file_path, frame_rec.frame_number)
            if frame is None:
                continue
            dets = self._detect_with_quality(frame, frame_rec)
            if dets:
                frames_with_faces += 1
            total_detections += len(dets)
            detections_per_frame.append(DetectionFrame(frame_rec, dets))
            # smooth per-frame progress so long detect stages stay live
            pct = 25 + ((idx + 1) / total) * 20
            self._emit(progress, "detect", round(pct, 1))
        report.detections_total = total_detections
        report.frames_with_faces = frames_with_faces
        self._emit(progress, "detect", 45)

        # ---- stage 5: ByteTrack over selected frames --------------------------
        self._emit(progress, "track", 50)
        self.tracker.reset()
        for det_frame in detections_per_frame:
            self.control.checkpoint()
            self.tracker.update(
                [{"box": d.box_xyxy, "confidence": d.confidence}
                 for d in det_frame.detections],
                det_frame.frame.frame_number,
                det_frame.frame.timestamp,
            )
        confirmed = [t for t in self.tracker.tracks if t.is_confirmed and t.observations]
        confirmed.sort(key=lambda t: t.first_seen)
        report.tracks_found = len(confirmed)
        self._emit(progress, "track", 60)
        self.control.checkpoint()

        # ---- stage 6: best face per track + stage 7: embed ---------------------
        self._emit(progress, "select", 62)
        tracks_with_face: List[Tuple[STrack, dict]] = []
        faces_saved = 0
        embeddings = 0
        for track in confirmed:
            self.control.checkpoint()
            best = self._select_best_face(track, detections_per_frame)
            if best is None:
                continue
            crop_path = save_jpg(
                best.aligned, face_dir,
                f"track{track.track_id}_f{best.frame_number}",
            )
            embedding = None
            if self.face_service is not None:
                try:
                    embedding = self.face_service.generate_embedding(best.aligned)
                    embeddings += 1
                except Exception as exc:
                    logger.warning(
                        "cctv.embed | track=%d frame=%d failed: %s",
                        track.track_id, best.frame_number, exc,
                    )
            faces_saved += 1
            tracks_with_face.append((
                track,
                {
                    "frame_number": best.frame_number,
                    "timestamp": best.timestamp,
                    "quality_score": best.quality_score,
                    "confidence": best.confidence,
                    "image_path": crop_path,
                    "box": best.box_xyxy,
                    "embedding": embedding,
                },
            ))
        report.faces_saved = faces_saved
        report.embeddings_generated = embeddings
        self._emit(progress, "select", 78)
        self.control.checkpoint()

        # ---- stage 8: persist ---------------------------------------------------
        self._persist(
            video_id,
            frames_selected,
            detections_per_frame,
            tracks_with_face,
            frame_dir,
        )
        self._emit(progress, "persist", 95)

        timer.stop()
        report.elapsed_ms = timer.elapsed_ms
        self.repo.update_counts(
            video_id,
            frame_count=len(frames_selected),
            person_count=len(tracks_with_face),
            face_count=faces_saved,
            embedding_count=embeddings,
        )
        self.repo.update_processing(video_id, STATUS_COMPLETED, progress=100.0)
        self._emit(progress, "done", 100)
        logger.info(
            "cctv.process | video=%d | frames=%d | faces=%d | tracks=%d | emb=%d | total=%.2fms",
            video_id, report.frames_selected, faces_saved,
            report.tracks_found, embeddings, report.elapsed_ms,
        )
        return report

    # ------------------------------------------------------------------
    # stage helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _frame_generator(cap, step: int, fps: float) -> Iterator[Tuple[int, float, np.ndarray]]:
        frame_number = 0
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                return
            if frame_number % step == 0:
                yield (frame_number, frame_number / fps, frame)
            frame_number += 1

    def _read_frame(self, path: str, frame_number: int) -> Optional[np.ndarray]:
        cap = open_video(path)
        if cap is None:
            return None
        try:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame_number))
            ok, frame = cap.read()
            return frame if ok else None
        finally:
            cap.release()

    def _detect_with_quality(
        self, frame: np.ndarray, frame_rec: SampleFrame
    ) -> List["Detection"]:
        """Detect faces and evaluate quality via the Sprint 3 engine."""
        if self.face_service is None:
            return []
        try:
            detections = self.face_service.detect_faces(frame)
            if not detections:
                return []
            aligned = self.face_service.align_faces(frame, detections)
            qualities = self.face_service.assess_quality_batch(
                frame, detections, aligned
            )
        except Exception as exc:
            logger.warning(
                "cctv.detect | frame=%d failed: %s", frame_rec.frame_number, exc
            )
            return []

        from backend.config.config import settings
        min_quality = settings.CCTV_FACE_QUALITY_MIN
        min_confidence = settings.CCTV_FACE_CONFIDENCE_MIN
        results: List[Detection] = []
        for det, al, quality in zip(detections, aligned, qualities):
            if quality.is_tiny or quality.score < min_quality:
                continue
            if det.confidence < min_confidence:
                continue
            results.append(Detection(
                frame_number=frame_rec.frame_number,
                timestamp=frame_rec.timestamp,
                box_xyxy=det.box.to_xyxy(),
                confidence=det.confidence,
                quality_score=quality.score,
                aligned=al.image,
            ))
        results.sort(key=lambda d: d.quality_score, reverse=True)
        return results

    @staticmethod
    def _select_best_face(
        track: STrack, detections_per_frame: List["DetectionFrame"]
    ) -> Optional["Detection"]:
        """Highest-quality detection observed for this track."""
        obs_by_frame = {o.frame_number: o for o in track.observations}
        best: Optional[Detection] = None
        for det_frame in detections_per_frame:
            obs = obs_by_frame.get(det_frame.frame.frame_number)
            if obs is None:
                continue
            for det in det_frame.detections:
                if CCTVPipeline._iou(det.box_xyxy, obs.box_xyxy) < 0.3:
                    continue
                if best is None or det.quality_score > best.quality_score:
                    best = det
        return best

    def _persist(
        self,
        video_id: int,
        frames_selected: List[SampleFrame],
        detections_per_frame: List["DetectionFrame"],
        tracks_with_face: List[Tuple[STrack, dict]],
        frame_dir: str,
    ) -> None:
        from backend.config.config import settings
        from backend.models.cctv import (
            FrameRecord,
            HistoricalEmbeddingRecord,
            HistoricalFaceRecord,
            TrackedPersonRecord,
        )

        frame_records = []
        for fr in frames_selected:
            saved_path = None
            if settings.CCTV_SAVE_FRAMES:
                frame = self._read_frame(
                    self.repo.get_video(video_id).file_path, fr.frame_number
                )
                if frame is not None:
                    saved_path = save_jpg(
                        frame, frame_dir, f"f{fr.frame_number}", quality=85
                    )
            frame_records.append(FrameRecord(
                video_id=video_id,
                frame_number=fr.frame_number,
                timestamp=fr.timestamp,
                scene_change=fr.is_scene_change,
                motion_score=fr.motion_score,
                saved_path=saved_path,
            ))
        if frame_records:
            self.db.add_all(frame_records)

        track_rows = []
        for track, face_info in tracks_with_face:
            first = track.observations[0]
            last = track.observations[-1]
            row = TrackedPersonRecord(
                video_id=video_id,
                track_id=track.track_id,
                entry_timestamp=track.first_seen,
                exit_timestamp=track.last_seen,
                first_seen=first.frame_number,
                last_seen=last.frame_number,
                frames_count=track.frames_count,
                movement=json.dumps(track.movement_points),
            )
            track_rows.append(row)
        if track_rows:
            self.db.add_all(track_rows)
            self.db.flush()

        for row, (track, face_info) in zip(track_rows, tracks_with_face):
            face = HistoricalFaceRecord(
                track_id=row.id,
                frame_number=face_info["frame_number"],
                timestamp=face_info["timestamp"],
                quality_score=face_info["quality_score"],
                confidence=face_info.get("confidence", 0.0),
                image_path=face_info["image_path"],
                box=json.dumps([float(v) for v in face_info["box"]])
                if face_info["box"] else None,
                is_best=True,
            )
            self.db.add(face)
            self.db.flush()
            emb = face_info.get("embedding")
            if emb is not None:
                record = HistoricalEmbeddingRecord(
                    face_id=face.id, model=emb.model_name
                )
                record.vector = emb.vector
                self.db.add(record)
            row.best_face_id = face.id
        self.db.commit()

    # ------------------------------------------------------------------
    @staticmethod
    def _iou(a: List[float], b: List[float]) -> float:
        x1 = max(a[0], b[0]); y1 = max(a[1], b[1])
        x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area_a = max(a[2] - a[0], 0.0) * max(a[3] - a[1], 0.0)
        area_b = max(b[2] - b[0], 0.0) * max(b[3] - b[1], 0.0)
        union = max(area_a + area_b - inter, 1e-6)
        return inter / union

    @staticmethod
    def _emit(progress: Optional[ProgressCallback], stage: str, pct: float) -> None:
        if progress:
            try:
                progress(stage, float(pct))
            except Exception:
                pass


# ----------------------------------------------------------------------
# Engine-local value objects
# ----------------------------------------------------------------------
@dataclass
class Detection:
    """A quality-accepted face detection inside one sampled frame."""
    frame_number: int
    timestamp: float
    box_xyxy: List[float]
    confidence: float
    quality_score: float
    aligned: np.ndarray          # aligned crop used for embedding/saving


@dataclass
class DetectionFrame:
    """All detections accepted within one sampled frame."""
    frame: SampleFrame
    detections: List[Detection] = field(default_factory=list)