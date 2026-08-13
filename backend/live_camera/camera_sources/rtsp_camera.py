"""
IP / RTSP camera source.

- authorized RTSP streams only (rtsp://user:pass@host/path)
- credentials are injected from the encrypted camera record; they are
  never written to logs
- FFmpeg backend with TCP transport (most reliable across firewalls)
  and a bounded open timeout
"""
from __future__ import annotations

from typing import Optional, Tuple

import cv2
import numpy as np

from backend.live_camera.camera_sources.base import CameraSource, validate_rtsp_url
from backend.live_camera.credentials.security import build_rtsp_url
from backend.utils.exceptions import InvalidRtspUrlError, StreamUnavailableError


class RtspCameraSource(CameraSource):
    """OpenCV VideoCapture wrapper for an authorized RTSP stream."""

    source_type = "RTSP"

    def __init__(
        self,
        source: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self.source = source
        self.username = username
        self.password = password
        self._cap: Optional[cv2.VideoCapture] = None

    # ------------------------------------------------------------------
    def open(self) -> bool:
        validate_rtsp_url(self.source)
        url = build_rtsp_url(self.source, self.username, self.password)
        self.release()
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            raise StreamUnavailableError(
                "RTSP stream could not be opened (check address, credentials "
                "and network permissions)"
            )
        # TCP transport: RTSP-over-UDP is frequently blocked in production
        cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 10000)
        try:
            cap.set(cv2.CAP_PROP_RTSP_TRANSPORT, cv2.CAP_PROP_RTSP_TRANSPORT_TCP)
        except Exception:
            pass
        self._cap = cap
        return True

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        if not self.is_open():
            return False, None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return False, None
        return True, frame

    def release(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None

    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    @property
    def width(self) -> Optional[int]:
        return int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)) if self._cap else None

    @property
    def height(self) -> Optional[int]:
        return int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) if self._cap else None

    def _safe_descriptor(self) -> str:
        # Strip any embedded credentials before the URL reaches a log.
        redacted = self.source
        if "@" in redacted:
            scheme, _, rest = redacted.partition("://")
            host, _, tail = rest.partition("/")
            redacted = f"{scheme}://***@{host}/{tail}"
        return redacted


class IpCameraSource(RtspCameraSource):
    """IP camera alias: same transport, explicit HTTP/RTSP source handling."""

    source_type = "IP"

    def open(self) -> bool:
        if not self.source.lower().startswith(("rtsp://", "http://")):
            raise InvalidRtspUrlError(
                "IP cameras require an rtsp:// or http:// stream URL"
            )
        return super().open()
