"""
Threaded frame capture engine.

A dedicated capture thread reads frames from the CameraSource as fast as
the transport allows, throttles them to the target FPS, keeps a bounded
thread-safe buffer, counts dropped frames, and handles automatic
reconnect with a configurable retry budget.

Inference never runs on this thread; the worker pulls the newest frame
on its own cadence (LIVE_INFERENCE_INTERVAL).
"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import List, Optional, Tuple

import numpy as np

from backend.config.config import settings
from backend.live_camera.camera_sources.base import CameraSource
from backend.live_camera.monitoring.performance_monitor import PerformanceMonitor
from backend.utils.exceptions import FrameReadFailedError, StreamUnavailableError
from backend.utils.logger import logger


class FrameCapture:
    """Thread-safe, throttled, reconnect-aware frame reader."""

    def __init__(
        self,
        source: CameraSource,
        target_fps: int = None,
        max_buffer: int = None,
        max_retries: int = None,
        retry_backoff: float = None,
    ):
        self.source = source
        self.target_fps = target_fps or settings.LIVE_FPS_TARGET
        self.max_buffer = max_buffer or settings.LIVE_MAX_BUFFER_FRAMES
        self.max_retries = max_retries or settings.LIVE_MAX_RETRIES
        self.retry_backoff = retry_backoff or settings.LIVE_RETRY_BACKOFF

        self._buffer: deque = deque(maxlen=self.max_buffer)
        self._lock = threading.Lock()
        self._frame_counter = 0
        self._kept_counter = 0
        self._read_errors = 0
        self._reconnect_attempts = 0
        self._last_kept_at = 0.0
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.monitor = PerformanceMonitor()

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name="frame-capture", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None
        self.source.release()

    # ------------------------------------------------------------------
    def latest_frame(self, timeout: float = 2.0) -> Tuple[bool, Optional[np.ndarray]]:
        """Return the newest buffered frame (or block briefly for one)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                if self._buffer:
                    return True, self._buffer[-1]
                if self._stop_event.is_set():
                    return False, None
            time.sleep(0.01)
        return False, None

    def is_connected(self) -> bool:
        return bool(self._thread and self._thread.is_alive()) and self.source.is_open()

    def _run(self) -> None:
        while not self._stop_event.is_set():
            if not self.source.is_open():
                if not self._connect_with_retries():
                    break
            self._capture_loop()

    # ------------------------------------------------------------------
    def _connect_with_retries(self) -> bool:
        attempt = 0
        while attempt < self.max_retries and not self._stop_event.is_set():
            attempt += 1
            self._reconnect_attempts += 1
            logger.info(
                "live.capture | reconnect attempt %d/%d | source=%s",
                attempt, self.max_retries, self.source.label(),
            )
            try:
                self.source.open()
                return True
            except (StreamUnavailableError, FrameReadFailedError) as exc:
                logger.warning(
                    "live.capture | reconnect %d failed: %s", attempt, exc
                )
                self._stop_event.wait(self.retry_backoff)
        logger.error("live.capture | giving up after %d attempts | source=%s",
                     self.max_retries, self.source.label())
        return False

    def _capture_loop(self) -> None:
        while not self._stop_event.is_set():
            ok, frame = self.source.read()
            if not ok or frame is None:
                self._read_errors += 1
                self.monitor.record_read_error()
                if not self._capture_failed():
                    return
                continue
            now = time.time()
            interval = 1.0 / max(float(self.target_fps), 1.0)
            if now - self._last_kept_at >= interval:
                with self._lock:
                    self._buffer.append(frame)
                self._last_kept_at = now
                self._kept_counter += 1
            self._frame_counter += 1
            self.monitor.record_frame(
                latency_ms=0.0, frame_kept=self._last_kept_at == now
            )

    def _capture_failed(self) -> bool:
        """Return True when the capture loop must exit (retry policy)."""
        consecutive = 0
        for _ in range(self.max_retries):
            if self._stop_event.is_set():
                return False
            time.sleep(self.retry_backoff)
            ok, frame = self.source.read()
            if ok and frame is not None:
                return True
            consecutive += 1
        return False

    # ------------------------------------------------------------------
    def stats(self) -> dict:
        with self._lock:
            return {
                "frames_read": self._frame_counter,
                "frames_kept": self._kept_counter,
                "frames_dropped": max(self._frame_counter - self._kept_counter, 0),
                "read_errors": self._read_errors,
                "reconnect_attempts": self._reconnect_attempts,
                "buffer_size": len(self._buffer),
                "connected": self.is_connected(),
                "width": self.source.width,
                "height": self.source.height,
            }

    @property
    def dropped_frames(self) -> int:
        return max(self._frame_counter - self._kept_counter, 0)
