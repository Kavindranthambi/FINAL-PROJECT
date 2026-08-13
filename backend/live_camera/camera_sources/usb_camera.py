"""
USB webcam source.

- device is addressed by its index (0..LIVE_USB_MAX_INDEX), never assumed 0
- on Windows the DirectShow backend (CAP_DSHOW) is preferred, with MSMF /
  ANY fallbacks for maximal driver compatibility
- ``discover_usb_cameras`` probes every index and reports what is found
"""
from __future__ import annotations

import platform
from typing import List, Optional, Tuple

import cv2
import numpy as np

from backend.config.config import settings
from backend.live_camera.camera_sources.base import CameraSource
from backend.utils.exceptions import (
    CameraPermissionDeniedError,
    StreamUnavailableError,
)


class UsbCameraSource(CameraSource):
    """OpenCV VideoCapture wrapper for a local USB webcam."""

    source_type = "USB"

    def __init__(self, index: int = 0):
        self.index = int(index)
        self._cap: Optional[cv2.VideoCapture] = None
        self._backend = "CAP_ANY"

    # ------------------------------------------------------------------
    def open(self) -> bool:
        self.release()
        backends = self._backend_candidates()
        last_error: Optional[Exception] = None
        for backend in backends:
            cap = cv2.VideoCapture(self.index, backend)
            if cap is None or not cap.isOpened():
                if cap is not None:
                    cap.release()
                last_error = StreamUnavailableError(
                    f"Camera index {self.index} could not be opened "
                    f"with {self._backend_name(backend)}"
                )
                continue
            self._cap = cap
            self._backend = self._backend_name(backend)
            return True
        if last_error is not None:
            raise last_error
        raise StreamUnavailableError(f"Camera index {self.index} is not available")

    @staticmethod
    def _backend_candidates() -> List[int]:
        if platform.system() == "Windows":
            return [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]
        return [cv2.CAP_V4L2, cv2.CAP_ANY]

    @staticmethod
    def _backend_name(backend: int) -> str:
        return {
            cv2.CAP_DSHOW: "CAP_DSHOW",
            cv2.CAP_MSMF: "CAP_MSMF",
            cv2.CAP_V4L2: "CAP_V4L2",
            cv2.CAP_ANY: "CAP_ANY",
        }.get(backend, "CAP_ANY")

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
        return f"index={self.index}"


def discover_usb_cameras(max_index: Optional[int] = None) -> List[dict]:
    """Probe camera indexes 0..max and report which are available.

    Returns a list of ``{"index": int, "available": bool, "name": str}``.
    ``name`` is best-effort (DirectShow camera names are not exposed by
    OpenCV), so devices are presented as ``Camera <index>``.
    """
    max_index = max_index if max_index is not None else settings.LIVE_USB_MAX_INDEX
    found: List[dict] = []
    for index in range(max_index + 1):
        source = UsbCameraSource(index)
        available = False
        try:
            available = bool(source.open())
        except (StreamUnavailableError, CameraPermissionDeniedError):
            available = False
        finally:
            source.release()
        found.append(
            {"index": index, "available": available, "name": f"Camera {index}"}
        )
    return found
