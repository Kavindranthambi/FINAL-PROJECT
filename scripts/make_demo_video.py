"""
Generate demo camera videos for the Live Camera Monitoring Engine.

These synthetic clips let the entire live pipeline (capture -> detection ->
tracking -> matching -> alerts -> stream) be exercised without any physical
camera hardware. A walking silhouette is animated across a lobby-like scene
with timestamp overlays, producing a plausible 640x480 CCTV feed.

Usage:
    python scripts/make_demo_video.py            # writes backend/demo_media/lobby.mp4
    python scripts/make_demo_video.py --frames 300 --fps 12

The produced file is purely synthetic (no real persons are recorded).
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.config.config import settings  # noqa: E402


def _draw_scene(frame: np.ndarray, t: float) -> None:
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (0, 0), (w, h), (28, 30, 38), -1)
    cv2.rectangle(frame, (0, h - 60), (w, h), (52, 55, 66), -1)
    for i in range(6):
        x0 = int((w / 6) * i)
        cv2.line(frame, (x0, h - 60), (x0, h), (70, 74, 88), 1)
    cv2.rectangle(frame, (int(w * 0.08), int(h * 0.10)), (int(w * 0.40), int(h * 0.36)), (42, 48, 62), -1)
    cv2.rectangle(frame, (int(w * 0.62), int(h * 0.14)), (int(w * 0.94), int(h * 0.34)), (38, 44, 58), -1)
    cv2.putText(frame, "LOBBY CAM 01", (24, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (120, 130, 150), 1, cv2.LINE_AA)
    cv2.putText(frame, time.strftime("%Y-%m-%d %H:%M:%S"), (w - 220, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (120, 130, 150), 1, cv2.LINE_AA)


def _draw_person(frame: np.ndarray, x: float, y: float, color: tuple) -> None:
    import math

    head_r = 14
    lean = math.sin(x / 40.0) * 6
    cv2.circle(frame, (int(x), int(y)), head_r, color, -1)
    cv2.line(frame, (int(x), int(y) + head_r), (int(x), int(y + 110)), color, 6)
    swing = math.sin(x / 25.0) * 12
    cv2.line(frame, (int(x), int(y + 40)), (int(x + swing), int(y + 105)), color, 5)
    cv2.line(frame, (int(x), int(y + 40)), (int(x - swing), int(y + 105)), color, 5)
    cv2.line(frame, (int(x), int(y + 110)), (int(x + lean), int(y + 165)), color, 6)
    cv2.line(frame, (int(x), int(y + 110)), (int(x - lean), int(y + 165)), color, 6)


def generate(frames: int = 600, fps: int = 10, name: str = "lobby.mp4") -> str:
    out_dir = settings.LIVE_DEMO_DIR
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, name)

    width, height = 640, 480
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(out_path, fourcc, fps, (width, height))
    if not writer.isOpened():
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        writer = cv2.VideoWriter(out_path, fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Could not create video writer for {out_path}")

    try:
        for i in range(frames):
            t = i / fps
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            _draw_scene(frame, t)
            x1 = 60 + (i * 3) % (width - 120)
            y1 = height - 200
            _draw_person(frame, x1, y1, (70, 120, 200))
            x2 = width - 60 - (i * 5) % (width - 120)
            _draw_person(frame, x2, height - 175, (60, 170, 120))
            writer.write(frame)
            if i % 60 == 0:
                print(f"  frame {i}/{frames}")
    finally:
        writer.release()

    size_mb = os.path.getsize(out_path) / (1024 * 1024)
    print(f"Wrote {out_path} ({frames} frames @ {fps} fps, {size_mb:.1f} MB)")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate demo camera videos")
    parser.add_argument("--frames", type=int, default=600)
    parser.add_argument("--fps", type=int, default=10)
    parser.add_argument("--name", default="lobby.mp4")
    args = parser.parse_args()
    generate(frames=args.frames, fps=args.fps, name=args.name)


if __name__ == "__main__":
    main()