"""
Runtime performance monitoring for live camera workers.

Tracks exponential-moving-average FPS, processing latency, dropped
frames, reconnect attempts, and (when psutil is installed) CPU and
memory usage of the worker process. GPU/CPU device is reported from the
Sprint 3 ModelManager.
"""
from __future__ import annotations

import threading
import time
from typing import Optional

from backend.utils.logger import logger


class PerformanceMonitor:
    """Per-camera EMA counters (thread-safe)."""

    def __init__(self, alpha: float = 0.2):
        self._lock = threading.Lock()
        self.alpha = float(alpha)
        self._fps = 0.0
        self._inference_ms = 0.0
        self._embedding_ms = 0.0
        self._search_ms = 0.0
        self._process_ms = 0.0
        self._frames_processed = 0
        self._read_errors = 0
        self._reconnect_attempts = 0
        self._dropped = 0
        self._started_at = time.time()

    # ------------------------------------------------------------------
    def record_frame(self, latency_ms: float, frame_kept: bool = True) -> None:
        with self._lock:
            if frame_kept:
                now = time.time()
                elapsed = now - self._started_at
                if elapsed > 0:
                    inst_fps = 1.0 / max(elapsed, 1e-6)
                    self._fps = (1 - self.alpha) * self._fps + self.alpha * inst_fps
                    self._started_at = now
            else:
                self._dropped += 1
            self._latency_ms = latency_ms

    def record_tick(self, inference_ms: float, embedding_ms: float,
                    search_ms: float, process_ms: float) -> None:
        with self._lock:
            self._inference_ms = (1 - self.alpha) * self._inference_ms + self.alpha * inference_ms
            self._embedding_ms = (1 - self.alpha) * self._embedding_ms + self.alpha * embedding_ms
            self._search_ms = (1 - self.alpha) * self._search_ms + self.alpha * search_ms
            self._process_ms = (1 - self.alpha) * self._process_ms + self.alpha * process_ms
            self._frames_processed += 1

    def record_read_error(self) -> None:
        with self._lock:
            self._read_errors += 1

    def record_reconnect(self) -> None:
        with self._lock:
            self._reconnect_attempts += 1

    # ------------------------------------------------------------------
    def snapshot(self) -> dict:
        with self._lock:
            return {
                "fps": round(self._fps, 1),
                "latency_ms": round(getattr(self, "_latency_ms", 0.0), 1),
                "inference_ms": round(self._inference_ms, 1),
                "embedding_ms": round(self._embedding_ms, 1),
                "search_ms": round(self._search_ms, 1),
                "process_ms": round(self._process_ms, 1),
                "frames_processed": self._frames_processed,
                "frames_dropped": self._dropped,
                "read_errors": self._read_errors,
                "reconnect_attempts": self._reconnect_attempts,
                "uptime_s": round(time.time() - self._started_at, 1),
            }

    @staticmethod
    def system_usage() -> dict:
        """CPU %, resident memory MB and AI device of this process."""
        usage = {"cpu_percent": None, "memory_mb": None, "device": None}
        try:
            import psutil
            proc = psutil.Process()
            usage["cpu_percent"] = round(proc.cpu_percent(interval=None), 1)
            usage["memory_mb"] = round(proc.memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass
        try:
            from backend.ai.face_engine.models.model_manager import ModelManager
            usage["device"] = ModelManager.get_instance().device_name
        except Exception:
            pass
        return usage
