"""
Demo camera source (safe development / demonstration mode).

Plays a pre-recorded authorized video file (or a procedurally generated
scene) so the entire live pipeline can be exercised without a real CCTV
infrastructure. The file loops automatically to simulate a live stream.
"""
from __future__ import annotations

import os
from typing import Optional, Tuple

import cv2
import numpy as np

from backend.live_camera.camera_sources.base import CameraSource
from backend.utils.exceptions import StreamUnavailableError


class DemoCameraSource(CameraSource):
    """Looping video-file source used in demo mode."""

    source_type = "DEMO"

    def __init__(self, source: str, loop: bool = True):
        self.source = DemoCameraSource._resolve_path(source)
        self.loop = loop
        self._cap: Optional[cv2.VideoCapture] = None

    @staticmethod
    def _resolve_path(source: str) -> str:
        """Resolve a bare demo name (e.g. 'lobby') to a media file.

        Resolution order: literal path if the file exists, then
        LIVE_DEMO_DIR/<name>.mp4, then LIVE_DEMO_DIR/<name>.
        """
        if os.path.isfile(source):
            return os.path.abspath(source)
        from backend.config.config import settings

        for candidate in (
            os.path.join(settings.LIVE_DEMO_DIR, f"{source}.mp4"),
            os.path.join(settings.LIVE_DEMO_DIR, source),
        ):
            if os.path.isfile(candidate):
                return os.path.abspath(candidate)
        return os.path.abspath(source)

    def open(self) -> bool:
        if not os.path.isfile(self.source):
            raise StreamUnavailableError(
                f"Demo video file not found: {self.source}"
            )
        self.release()
        cap = cv2.VideoCapture(self.source)
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            raise StreamUnavailableError(
                f"Demo video file could not be decoded: {self.source}"
            )
        self._cap = cap
        return True

    def read(self) -> Tuple[bool, Optional[np.ndarray]]:
        if not self.is_open():
            return False, None
        ok, frame = self._cap.read()
        if ok and frame is not None:
            return True, frame
        if self.loop:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self._cap.read()
            if ok and frame is not None:
                return True, frame
        return False, None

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
        return os.path.basename(self.source)


def create_source(camera: dict) -> CameraSource:
    """Factory: build the CameraSource for a camera record dict."""
    from backend.live_camera.camera_sources.rtsp_camera import (
        IpCameraSource,
        RtspCameraSource,
    )
    from backend.live_camera.camera_sources.usb_camera import UsbCameraSource

    camera_type = (camera.get("type") or "USB").upper()
    if camera_type == "USB":
        try:
            index = int(camera.get("source") or "0")
        except ValueError:
            index = 0
        return UsbCameraSource(index)
    if camera_type == "RTSP":
        return RtspCameraSource(
            camera["source"], camera.get("username"), camera.get("password")
        )
    if camera_type == "IP":
        return IpCameraSource(
            camera["source"], camera.get("username"), camera.get("password")
        )
    if camera_type == "DEMO":
        return DemoCameraSource(camera["source"])
    raise StreamUnavailableError(f"Unsupported camera type: {camera_type}")
