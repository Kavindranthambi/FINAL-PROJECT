"""Generate synthetic CCTV-style test recordings for the Historical CCTV module.

Usage:
    python scripts/generate_test_videos.py --count 3 --duration 6 --output media/cctv_sample
"""
import argparse
import os
from pathlib import Path

import cv2
import numpy as np


def _moving_box(width: int, height: int, t: float, duration: float) -> tuple[int, ...]:
    """A slowly walking person: sweeps left->right with a gentle bob, clamped in-bounds."""
    cx = int(width * (0.5 + 0.22 * (2 * (t / duration) - 1)))
    cy = int(height * (0.45 + 0.05 * np.sin(2 * np.pi * (t / duration))))
    rw, rh = width // 14, height // 4
    x1, y1 = max(0, cx - rw), max(0, cy - rh)
    return (x1, y1, min(width - 1, cx + rw), min(height - 1, cy + rh))


def _make_face(mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A small blob that looks face-ish under a detection model."""
    face = np.full((150, 150, 3), 0, np.uint8)
    cv2.circle(face, (75, 75), 62, (198, 178, 128), -1)
    eye = rng.integers(30, 80)
    cv2.circle(face, (59, 66), 6, (18, 18, 18), -1)
    cv2.circle(face, (91, 70), 6, (18, 18, 18), -1)
    cv2.ellipse(face, (75, 100), (18, 10), 0, 0, 180, (60, 45, 40), 2)
    return face[12:138, 12:138]


def generate_video(
    path: str,
    duration: float,
    fps: int,
    width: int,
    height: int,
    seed: int,
    face_image: str | None = None,
    face_size: int = 0,
) -> None:
    """Generate a synthetic CCTV-style recording.

    With ``face_image`` a real face photo is pasted into the moving region so
    the RetinaFace detector used by the pipeline finds a face and creates an
    embedding. Without it a stylized avatar is used (usually missed by real
    detectors). ``face_size`` overrides the paste-box size in pixels (set it
    large enough that the crop exceeds the engine's MIN_FACE_EDGE=32px).
    """
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Could not open video writer for {path}")

    face_source: np.ndarray | None = None
    if face_image:
        face_source = cv2.imread(face_image)
        if face_source is None:
            raise RuntimeError(f"Could not read face image: {face_image}")

    rng = np.random.default_rng(seed)
    frame_count = 0
    total = int(duration * fps)
    for i in range(total):
        t = i / fps
        frame = np.full((height, width, 3), 24, np.uint8)
        frame += rng.normal(0, 3, frame.shape).astype(np.int16).clip(-12, 12).astype(np.uint8)

        box = _moving_box(width, height, t, duration)
        x1, y1, x2, y2 = box
        if face_size > 0:
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            x1, y1 = max(0, cx - face_size // 2), max(0, cy - face_size // 2)
            x2, y2 = min(width - 1, cx + face_size // 2), min(height - 1, cy + face_size // 2)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (60, 70, 90), -1)

        subject: np.ndarray
        if face_source is not None:
            subject = face_source
        else:
            subject = _make_face(np.zeros((1, 1), np.uint8), rng)
        fw = x2 - x1
        fh = y2 - y1
        resized = cv2.resize(subject, (fw, fh), interpolation=cv2.INTER_AREA)
        frame[y1 : y1 + fh, x1 : x1 + fw] = cv2.addWeighted(
            frame[y1 : y1 + fh, x1 : x1 + fw], 0.25, resized, 0.75, 0
        )

        if i % (fps * 2) == 0:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            r1 = rng.integers(0, width - 200)
            c1 = rng.integers(0, height - 200)
            frame[c1 : c1 + 200, r1 : r1 + 200] = cv2.cvtColor(
                cv2.resize(gray, (200, 200)), cv2.COLOR_GRAY2BGR
            )
        writer.write(frame)
        frame_count += 1

    writer.release()

    cap = cv2.VideoCapture(str(path))
    actual = 0
    while True:
        ok, _ = cap.read()
        if not ok:
            break
        actual += 1
    cap.release()
    if actual < 5:
        raise RuntimeError(f"Generated video is not decodable ({path})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=3, help="Number of videos to generate")
    parser.add_argument("--duration", type=float, default=6.0, help="Duration of each video (seconds)")
    parser.add_argument("--fps", type=int, default=25, help="Frames per second")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--output", default="media/cctv_sample", help="Output directory")
    parser.add_argument(
        "--face-image",
        default=None,
        help="Path to a real face photo pasted into each frame (detectable by RetinaFace)",
    )
    parser.add_argument(
        "--face-size",
        type=int,
        default=0,
        help="Override paste-box size in pixels (default: auto ~1/14 of width)",
    )
    args = parser.parse_args()

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    for i in range(1, args.count + 1):
        dest = out / f"cctv_sample_{i}.mp4"
        dest.unlink(missing_ok=True)
        generate_video(
            str(dest), args.duration, args.fps, args.width, args.height, seed=i,
            face_image=args.face_image, face_size=args.face_size,
        )
        print(f"wrote {dest} ({args.duration}s @ {args.fps}fps, {args.width}x{args.height}) in {os.path.getsize(dest) / 1024:.0f} KiB")


if __name__ == "__main__":
    main()