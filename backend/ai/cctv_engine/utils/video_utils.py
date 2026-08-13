"""Video helpers: OpenCV frame I/O, safe paths, alpha-numeric naming."""
from __future__ import annotations

import os
import re
import uuid
from typing import Optional, Tuple

import cv2
import numpy as np

from backend.config.config import settings
from backend.utils.logger import logger


ALLOWED_VIDEO_EXTENSIONS = {
    e.strip().lower().lstrip(".") for e in settings.CCTV_ALLOWED_EXTENSIONS.split(",")
}


def normalize_filename(name: str) -> str:
    """Keep only safe filename characters (unicode-safe, re-encoded ascii)."""
    stem, ext = os.path.splitext(os.path.basename(name or "video"))
    safe = re.sub(r"[^\w.-]+", "_", stem, flags=re.UNICODE)
    safe = safe.strip("._")
    safe = safe[:120] or "video"
    ext = ext if ext and ext.lower().lstrip(".") in ALLOWED_VIDEO_EXTENSIONS else ".mp4"
    return f"{safe}{ext.lower()}"


def extension_allowed(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lstrip(".").lower()
    return ext in ALLOWED_VIDEO_EXTENSIONS


def unique_upload_path(filename: str, upload_dir: Optional[str] = None) -> str:
    """Allocate a collision-free path under the upload directory."""
    root = upload_dir or settings.CCTV_UPLOAD_DIR
    os.makedirs(root, exist_ok=True)
    key = f"{uuid.uuid4().hex[:16]}_{normalize_filename(filename)}"
    return os.path.abspath(os.path.join(root, key))


def open_video(path: str):
    """Open a video file with OpenCV; None on failure."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        cap.release()
        return None
    return cap


def read_frame_safe(cap, frame_number: int):
    """Seek to an absolute frame; returns (ok, BGR ndarray)."""
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(frame_number))
    ok, frame = cap.read()
    if not ok or frame is None:
        return False, None
    return True, frame


def frame_paths(video_id: int) -> Tuple[str, str]:
    """Directories for frame jpgs and face crops of one video."""
    frame_dir = os.path.abspath(
        os.path.join(settings.CCTV_OUTPUT_DIR, "frames", f"video_{video_id}")
    )
    face_dir = os.path.abspath(
        os.path.join(settings.CCTV_OUTPUT_DIR, "faces", f"video_{video_id}")
    )
    os.makedirs(frame_dir, exist_ok=True)
    os.makedirs(face_dir, exist_ok=True)
    return frame_dir, face_dir


def save_jpg(image: np.ndarray, directory: str, name: str, quality: int = 92) -> str:
    os.makedirs(directory, exist_ok=True)
    path = os.path.abspath(os.path.join(directory, f"{name}.jpg"))
    ok, encoded = cv2.imencode(
        ".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality]
    )
    if not ok:
        raise RuntimeError(f"Could not encode frame to JPEG: {path}")
    with open(path, "wb") as fh:
        fh.write(encoded.tobytes())
    return path