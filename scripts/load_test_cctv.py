"""
load_test_cctv.py - soak test for the Historical CCTV Analytics API.

Uploads a batch of generated test videos, polls their processing status
and reports throughput / latency. Helps validate the local task manager
under load.

Usage:
    python scripts/load_test_cctv.py --videos 5 --duration 3 --concise

Requires a running backend with seeded users; login uses the default
investigator account (override with environment variables).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import cv2
import numpy as np
import requests

API = os.getenv("CCTV_API_URL", "http://localhost:8000/api/v1")
EMAIL = os.getenv("CCTV_TEST_EMAIL", "investigator@thirdeye.gov")
PASSWORD = os.getenv("CCTV_TEST_PASSWORD", "Investigator#2026")


def make_video(path: str, seconds: int, size: int = 480) -> None:
    writer = cv2.VideoWriter(
        path, cv2.VideoWriter_fourcc(*"mp4v"), 12.0, (size, size)
    )
    for i in range(seconds * 12):
        frame = np.zeros((size, size, 3), dtype=np.uint8)
        x = int(40 + i * 6)
        cv2.rectangle(frame, (x, size // 3), (x + 60, size // 3 + 90),
                      (255, 255, 255), -1)
        if i % 15 == 0:  # periodic scene cut
            frame[:, :] = (np.random.rand(size, size, 3) * 120).astype(np.uint8)
        writer.write(frame)
    writer.release()


def login() -> str:
    resp = requests.post(f"{API}/auth/login", json={
        "email": EMAIL, "password": PASSWORD,
    }, timeout=15)
    resp.raise_for_status()
    return resp.json()["access_token"]


def upload_and_wait(token: str, video_path: str, timeout_s: int = 300) -> dict:
    headers = {"Authorization": f"Bearer {token}"}
    with open(video_path, "rb") as fh:
        files = {"file": (os.path.basename(video_path), fh, "video/mp4")}
        resp = requests.post(f"{API}/cctv/videos", headers=headers, files=files,
                             timeout=60)
        resp.raise_for_status()
    video_id = resp.json()["video_id"]

    started = time.time()
    while time.time() - started < timeout_s:
        status = requests.get(
            f"{API}/cctv/videos/{video_id}/status", headers=headers, timeout=15
        ).json()
        if status["processing_status"] in ("completed", "failed", "cancelled"):
            return {
                "video_id": video_id,
                "status": status["processing_status"],
                "progress": status["processing_progress"],
                "elapsed_s": round(time.time() - started, 2),
                "error": status.get("error_message"),
            }
        time.sleep(1.0)
    return {"video_id": video_id, "status": "timeout", "elapsed_s": timeout_s}


def main() -> None:
    parser = argparse.ArgumentParser(description="CCTV API load test")
    parser.add_argument("--videos", type=int, default=3, help="videos to upload")
    parser.add_argument("--duration", type=int, default=3, help="video length (s)")
    parser.add_argument("--parallel", type=int, default=1, help="parallel uploads")
    args = parser.parse_args()

    print(f"[*] login {EMAIL}")
    token = login()

    tmp = tempfile.mkdtemp(prefix="cctv_load_")
    paths = []
    for i in range(args.videos):
        path = os.path.join(tmp, f"load_{i}.mp4")
        make_video(path, args.duration)
        paths.append(path)
        print(f"[*] generated {path} ({args.duration * 12} frames)")

    print(f"[*] uploading {args.videos} videos (parallel={args.parallel})")
    started = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures = [pool.submit(upload_and_wait, token, p) for p in paths]
        for future in as_completed(futures):
            results.append(future.result())
    wall = time.time() - started

    ok = [r for r in results if r["status"] == "completed"]
    failed = [r for r in results if r["status"] != "completed"]
    avg = sum(r["elapsed_s"] for r in ok) / len(ok) if ok else 0.0
    print(f"\n[*] wall time: {wall:.1f}s")
    print(f"[*] completed: {len(ok)}/{args.videos} | failed: {len(failed)}")
    print(f"[*] avg per-video processing: {avg:.1f}s")
    for r in ok:
        print(f"    video {r['video_id']}: {r['status']} in {r['elapsed_s']}s @ {r['progress']}%")
    for r in failed:
        print(f"    video {r['video_id']}: {r['status']} {r.get('error', '')}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())