"""
Filesystem layout + static URL helpers for live camera artifacts.

Snapshots (best-face crops) are persisted under LIVE_OUTPUT_DIR and
served by FastAPI at LIVE_OUTPUT_PREFIX (/static/live).
"""
from __future__ import annotations

import os
from typing import Optional

import cv2
import numpy as np

from backend.config.config import settings


def live_output_root() -> str:
    root = os.path.abspath(settings.LIVE_OUTPUT_DIR)
    os.makedirs(root, exist_ok=True)
    return root


def camera_session_dir(camera_id: int, session_id: int) -> str:
    directory = os.path.join(
        live_output_root(), str(camera_id), str(session_id)
    )
    os.makedirs(directory, exist_ok=True)
    return directory


def save_face_snapshot(camera_id: int, session_id: int, track_id: int,
                       frame_number: int, crop: np.ndarray) -> str:
    """Persist a best-face crop and return its absolute path."""
    directory = camera_session_dir(camera_id, session_id)
    filename = f"track{track_id}_f{frame_number}.jpg"
    path = os.path.join(directory, filename)
    ok, buf = cv2.imencode(
        ".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), settings.LIVE_SNAPSHOT_QUALITY]
    )
    if ok:
        with open(path, "wb") as handle:
            handle.write(buf.tobytes())
    return path


def static_face_url(abs_path: Optional[str]) -> Optional[str]:
    """Convert an absolute snapshot path into the served /static/live URL."""
    if not abs_path:
        return None
    root = os.path.abspath(settings.LIVE_OUTPUT_DIR)
    norm = os.path.normpath(abs_path)
    if norm.startswith(root):
        rel = os.path.relpath(norm, root).replace("\\", "/")
        return f"{settings.LIVE_OUTPUT_PREFIX}/{rel}"
    return None