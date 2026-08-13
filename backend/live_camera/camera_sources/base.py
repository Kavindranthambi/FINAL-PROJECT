"""
Camera source interface.

Every camera transport (USB webcam, IP/RTSP stream, demo video file)
implements ``CameraSource`` so the capture engine can treat them
identically and new transports can be added without touching the
pipeline (architectural rule 6).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Tuple

import numpy as np

from backend.utils.exceptions import (
    CameraPermissionDeniedError,
    FrameReadFailedError,
    InvalidRtspUrlError,
    StreamUnavailableError,
    UnsupportedCameraError,
)


class CameraSource(ABC):
    """Abstract transport that yields raw BGR frames."""

    source_type: str = "generic"

    @abstractmethod
    def open(self) -> bool:
        """Open the transport. Raise a LiveCameraError subclass on failure."""

    @abstractmethod
    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        """Return ``(ok, frame)``. ``ok=False`` signals a transient failure."""

    @abstractmethod
    def release(self) -> None:
        """Close the transport."""

    @abstractmethod
    def is_open(self) -> bool:
        """Whether the transport currently holds an open handle."""

    @property
    @abstractmethod
    def width(self) -> Optional[int]:
        """Native frame width, or None when closed."""

    @property
    @abstractmethod
    def height(self) -> Optional[int]:
        """Native frame height, or None when closed."""

    def label(self) -> str:
        """Human-readable description used in logs (never includes secrets)."""
        return f"{self.source_type}({self._safe_descriptor()})"

    def _safe_descriptor(self) -> str:
        return "?"


def validate_rtsp_url(source: str) -> None:
    """Validate an RTSP URL shape before attempting to open it."""
    if not source.lower().startswith("rtsp://"):
        raise InvalidRtspUrlError(
            "RTSP cameras require an rtsp:// URL (rtsp://user:pass@host/path)"
        )
    body = source[len("rtsp://"):]
    if not body or "/" not in body and len(body) < 4:
        raise InvalidRtspUrlError("RTSP URL is missing a host")
    if any(ch in source for ch in (" ", "\n", "\t")):
        raise InvalidRtspUrlError("RTSP URL must not contain whitespace")


__all__ = [
    "CameraSource",
    "validate_rtsp_url",
    "CameraPermissionDeniedError",
    "FrameReadFailedError",
    "InvalidRtspUrlError",
    "StreamUnavailableError",
    "UnsupportedCameraError",
]
