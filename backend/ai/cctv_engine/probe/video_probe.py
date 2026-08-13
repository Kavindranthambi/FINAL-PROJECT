"""
Video metadata probe - extracts FPS, duration, codec, resolution and
camera metadata from an uploaded video.

Uses ffprobe when the binary is on PATH (full ffmpeg metadata, incl.
rotation tags), otherwise falls back to OpenCV statistics (frame count /
fps / width / height). Probing never fails the pipeline: unreadable
videos are reported instead.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Optional

import cv2

from backend.utils.logger import logger


@dataclass
class VideoMetadata:
    """Normalized metadata of one video file."""
    filename: str
    file_size: int = 0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    duration: float = 0.0          # seconds
    frame_count: int = 0
    codec: Optional[str] = None
    rotation: float = 0.0
    camera_make: Optional[str] = None
    camera_model: Optional[str] = None
    has_audio: bool = False
    source: str = "opencv"          # ffprobe | opencv

    def is_readable(self) -> bool:
        return self.width > 0 and self.height > 0 and self.duration > 0

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "file_size": self.file_size,
            "width": self.width,
            "height": self.height,
            "fps": round(self.fps, 3),
            "duration": round(self.duration, 3),
            "frame_count": self.frame_count,
            "codec": self.codec,
            "rotation": self.rotation,
            "has_audio": self.has_audio,
            "source": self.source,
        }


def probe_with_ffprobe(path: str, file_size: int = 0) -> Optional[VideoMetadata]:
    """Probe with ffprobe; returns None when unavailable/failed."""
    bin_path = shutil.which("ffprobe")
    if not bin_path:
        return None
    try:
        result = subprocess.run(
            [bin_path, "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", path],
            capture_output=True,
            timeout=30,
        )
        if result.returncode != 0:
            return None
        payload = json.loads(result.stdout.decode("utf-8", errors="replace"))
        streams = payload.get("streams", [])
        video_stream = next(
            (s for s in streams if s.get("codec_type") == "video"), None
        )
        if not video_stream:
            return None
        fmt = payload.get("format", {})
        width = int(video_stream.get("width") or 0)
        height = int(video_stream.get("height") or 0)
        fps = _parse_fps(
            video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
        )
        duration = float(
            video_stream.get("duration") or fmt.get("duration") or 0.0
        )
        rotate_tag = video_stream.get("tags", {}).get("rotate")
        md = VideoMetadata(
            filename=os.path.basename(path),
            file_size=file_size or os.path.getsize(path),
            width=width,
            height=height,
            fps=fps,
            duration=duration,
            frame_count=int(video_stream.get("nb_frames") or 0),
            codec=video_stream.get("codec_name"),
            rotation=float(rotate_tag) if rotate_tag else 0.0,
            has_audio=any(s.get("codec_type") == "audio" for s in streams),
            source="ffprobe",
        )
        return md if md.is_readable() else None
    except Exception as exc:
        logger.warning("ffprobe failed for %s: %s", path, exc)
        return None


def _parse_fps(rate: Optional[str]) -> float:
    if not rate:
        return 0.0
    parts = str(rate).split("/")
    try:
        if len(parts) == 2 and float(parts[1]) > 0:
            return float(parts[0]) / float(parts[1])
        return float(parts[0])
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_with_opencv(path: str, file_size: int = 0) -> Optional[VideoMetadata]:
    """Probe with OpenCV VideoCapture (no external binaries)."""
    try:
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            cap.release()
            return None
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(cap.get(cv2.CAP_PROP_FPS))
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        codec_int = int(cap.get(cv2.CAP_PROP_FOURCC))
        codec = None
        if codec_int:
            codec = "".join(
                chr((codec_int >> (8 * i)) & 0xFF) for i in range(4)
            ).strip()
        duration = frame_count / fps if fps > 0 else 0.0
        cap.release()
        md = VideoMetadata(
            filename=os.path.basename(path),
            file_size=file_size or os.path.getsize(path),
            width=width,
            height=height,
            fps=fps,
            duration=duration,
            frame_count=frame_count,
            codec=codec,
            source="opencv",
        )
        return md if md.is_readable() else None
    except Exception as exc:
        logger.warning("OpenCV probe failed for %s: %s", path, exc)
        return None


def probe_video(path: str, file_size: int = 0) -> VideoMetadata:
    """Best-effort probe: prefer ffprobe, fall back to OpenCV."""
    metadata = probe_with_ffprobe(path, file_size) or probe_with_opencv(path, file_size)
    if metadata is None:
        return VideoMetadata(filename=os.path.basename(path), file_size=file_size)
    return metadata