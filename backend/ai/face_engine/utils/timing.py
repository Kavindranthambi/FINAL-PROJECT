"""
Lightweight timing context manager for performance logging
(processing time, inference time) required by the logging contract.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator

from backend.utils.logger import logger


@contextmanager
def timed(operation: str, **context) -> Iterator[None]:
    """Log execution time of a block, e.g.:

    with timed("face.detect", image_size=(640, 480), model="retinaface"):
        detections = detector.detect(image)
    """
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        context_str = " ".join(f"{k}={v}" for k, v in context.items())
        suffix = f" | {context_str}" if context_str else ""
        logger.info("timing | op=%s | %.2f ms%s", operation, elapsed_ms, suffix)


class Timer:
    """Manual timer object for fine-grained stage metrics."""

    def __init__(self) -> None:
        self._started_at: float | None = None
        self.elapsed_ms: float = 0.0

    def start(self) -> "Timer":
        self._started_at = time.perf_counter()
        return self

    def stop(self) -> float:
        if self._started_at is None:
            return 0.0
        self.elapsed_ms = (time.perf_counter() - self._started_at) * 1000.0
        self._started_at = None
        return self.elapsed_ms

    def __enter__(self) -> "Timer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
