"""
WebSocket hub for live camera metadata.

The engine publishes small JSON payloads (stats, track boxes, matches,
alerts) per camera; browsers subscribe to ``/api/v1/ws/live/{camera_id}``.
Heavy payloads (video frames, embeddings) never cross this channel -
video is transported separately via the MJPEG stream endpoint.
"""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Dict, List, Optional

from fastapi import WebSocket

from backend.config.config import settings
from backend.utils.logger import logger


class WebSocketManager:
    """Thread-safe fan-out of metadata messages per camera."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: Dict[int, List[WebSocket]] = {}
        self._loops: Dict[int, asyncio.AbstractEventLoop] = {}

    @classmethod
    def get_instance(cls) -> "WebSocketManager":
        if not hasattr(cls, "_instance"):
            cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------
    def connect(self, camera_id: int, websocket: WebSocket) -> None:
        with self._lock:
            self._subscribers.setdefault(camera_id, []).append(websocket)

    def disconnect(self, camera_id: int, websocket: WebSocket) -> None:
        with self._lock:
            subs = self._subscribers.get(camera_id)
            if subs and websocket in subs:
                subs.remove(websocket)
            if subs is not None and not subs:
                self._subscribers.pop(camera_id, None)

    def register_loop(self, camera_id: int, loop: asyncio.AbstractEventLoop) -> None:
        with self._lock:
            self._loops[camera_id] = loop

    # ------------------------------------------------------------------
    def broadcast(self, camera_id: int, payload: dict) -> None:
        """Send a payload to every subscriber of a camera (thread-safe)."""
        with self._lock:
            subscribers = list(self._subscribers.get(camera_id, []))
            loop = self._loops.get(camera_id)
        if not subscribers or loop is None:
            return
        try:
            message = json.dumps(payload, default=str)
        except (TypeError, ValueError):
            return
        asyncio.run_coroutine_threadsafe(
            self._deliver(subscribers, message), loop
        )

    async def _deliver(self, subscribers: List[WebSocket], message: str) -> None:
        dead: List[WebSocket] = []
        for ws in subscribers:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(0, ws)

    # ------------------------------------------------------------------
    def heartbeat(self, camera_id: int, status: str, reconnect_attempts: int = 0) -> None:
        """Periodic liveness ping (used by the worker loop)."""
        self.broadcast(
            camera_id,
            {
                "type": "camera_status",
                "camera_id": camera_id,
                "status": status,
                "reconnect_attempts": reconnect_attempts,
            },
        )

    def close_all(self, camera_id: int) -> None:
        with self._lock:
            subscribers = list(self._subscribers.pop(camera_id, []))
            loop = self._loops.pop(camera_id, None)
        if subscribers and loop is not None:
            asyncio.run_coroutine_threadsafe(
                self._close_all(subscribers), loop
            )

    async def _close_all(self, subscribers: List[WebSocket]) -> None:
        for ws in subscribers:
            try:
                await ws.close()
            except Exception:
                pass
