# Sprint 4 — Historical CCTV Analytics Engine

Uploaded CCTV recordings are analyzed by a reusable AI pipeline that
probes metadata, smart-samples frames, detects and quality-gates faces,
tracks identities across time with ByteTrack, persists best-face
snapshots + ArcFace embeddings, and exposes a searchable forensic
timeline (API + web UI).

```
                      ┌──────────────────────────────────────────────────┐
  HTTP/upload ───────▶│  FastAPI  /api/v1/cctv/*                        │
                      │  CCTVController  ──▶  CCTVService               │
                      │        │                │                       │
                      │        ▼                ▼                       │
                      │   VideoTaskManager ──▶  CCTVPipeline            │
                      │   (local thread |      │                        │
                      │    celery worker)      ▼                        │
                      │                  probe → sample → detect        │
                      │                  → track → select → embed       │
                      │                              │                  │
                      │                              ▼                  │
                      │   CCTVRepository ──▶ SQLAlchemy (5 tables)      │
                      │   HistoricalFaceSearch ──▶ Faiss | numpy        │
                      └──────────────────────────────────────────────────┘
```

## Processing pipeline (`CCTVPipeline`)

| Stage | Module | Notes |
|-------|--------|-------|
| 1. probe | `probe/video_probe.py` | ffprobe metadata first, OpenCV fallback (fps/duration/resolution/codec); rotation + camera tags when present |
| 2. sample | `sampling/smart_sampler.py` | ~1 candidate frame per `CCTV_SAMPLING_INTERVAL`s; keeps scene-change frames (histogram shift ≥ `CCTV_SCENE_CHANGE_THRESHOLD`), motion frames (normalized diff ≥ 0.08) and temporal anchors every 10 frames |
| 3. detect | Sprint 3 `FaceService` | RetinaFace (insightface `buffalo_l`) per sampled frame; debug-visible provider switch `CCTV_DETECTION_PROVIDER` |
| 4. quality | Sprint 3 `FaceQualityAssessor` | blur / brightness / pose / resolution gates; faces dropped when tiny or `score < CCTV_FACE_QUALITY_MIN` or `confidence < CCTV_FACE_CONFIDENCE_MIN` |
| 5. track | `tracking/bytetrack.py` | ByteTrack (Kalman 8-dim + two-stage Hungarian matching). Face box = person proxy. Tracks confirmed after 2 hits, terminated after `CCTV_TRACK_MAX_MISSED` misses |
| 6. select | `services/cctv_pipeline.py` | best-quality snapshot per track (IoU ≥ 0.3 attachment, highest quality wins) |
| 7. embed | Sprint 3 ArcFace | 512-d embedding per kept face, stored on `historical_embeddings` |
| 8. persist | `models/cctv.py` + `repositories/cctv_repository.py` | `videos`, `frames`, `tracked_persons`, `historical_faces`, `historical_embeddings` |

Every stage reports progress (0–100%) and honors cooperative
cancel/pause/resume via `PipelineControl` (local) or Redis flags
(celery). The `videos.processing_status` row is the UI's source of
truth.

Progress is smooth, not stepwise: the detect stage emits a per-frame
percentage (25→45) instead of a single checkpoint, and the task manager
persists live stage progress to the DB (throttled to ~1 write/second)
so the video list's progress bar advances while a job runs.

Crash recovery: on startup `main._recover_stale_jobs()` marks any video
left in `queued`/`processing` as `failed` ("Processing interrupted by
server restart"), and `POST /videos/{id}/process` accepts a video whose
DB row says `processing` when no live job exists — a stale row can
always be re-kicked off instead of being stuck forever.

## Tables

| Table | Description |
|-------|-------------|
| `videos` | recording + sha256 dedup, probe metadata, processing lifecycle (`uploaded/queued/processing/paused/completed/failed/cancelled`), counts |
| `frames` | sampled frame per video (unique per frame_number), scene-change flag, motion score, saved jpg path |
| `tracked_persons` | ByteTrack identity: entry/exit timestamps, first/last frame, frame count, JSON movement timeline, best face link |
| `historical_faces` | quality-scored face snapshot, box, crop path, timestamp |
| `historical_embeddings` | 512-d ArcFace vectors + model provenance (searchable) |

## Upload validation (`CCTVService.upload`)

| Rule | Config | Default |
|------|--------|---------|
| extension | `CCTV_ALLOWED_EXTENSIONS` | mp4, avi, mov, mkv |
| max size | `CCTV_MAX_VIDEO_BYTES` | 2 GB (streamed; also sha256-hashed) |
| dedup | sha256 of the stream | duplicate → 409 + existing video_id |
| decodability | ffprobe / OpenCV probe | undecodable → 415 |
| duration | `CCTV_MIN/MAX_DURATION_SECONDS` | 1 s – 2 h |
| resolution | `CCTV_MIN_VIDEO_RESOLUTION` (shortest edge) | 320 px |

## API surface (`/api/v1/cctv`, auth: Super Admin / Admin / Investigator)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/videos` | upload (multipart `file`, optional `camera_id`, `auto_start`) |
| POST | `/videos/batch` | multipart batch upload; returns per-file status (up, duplicate, rejected) |
| GET | `/videos` | paged list (+ `status`, `camera_id` filters) |
| GET | `/videos/{id}` | metadata |
| GET | `/videos/{id}/file` | raw MP4 range streaming (video playback) |
| DELETE | `/videos/{id}` | delete + derived artifacts |
| POST | `/videos/{id}/process` · `/pause` · `/resume` · `/cancel` | lifecycle control |
| GET | `/videos/{id}/status` | live progress + stage |
| GET | `/videos/{id}/frames` · `/tracks` · `/faces` | gallery payloads (faces include `embedding_id` + `embedding_model` when embedded) |
| GET | `/search/faces` | metadata filters (camera/date/timestamp/quality) |
| POST | `/search/similar` | embedding or photo → top-K historical matches |
| GET | `/analytics` | summary counters + storage |

Re-processing a video is safe: `POST /videos/{id}/process` first wipes the
previous analysis (`frames`/`tracks`/`faces`/`embeddings`), so the run can
never hit a UNIQUE conflict. `set_video_probe` only writes a whitelisted
key set (duration, fps, width, height, codec, rotation) and reports the
true transient count; a non-failed status always clears `error_message`.

Derived images are served from `/static/cctv/...` (`CCTV_OUTPUT_PREFIX`).

## Async backends

* **local (default)** — `tasks/video_task_manager.py` in-process
  ThreadPoolExecutor; one job per video, private DB session, direct
  `PipelineControl`.
* **celery** — set `CCTV_PROCESSING_BACKEND=celery`; worker:
  `celery -A backend.tasks.celery_app worker --loglevel=info`
  (Redis broker + result backend; control via `cctv:cancel:{id}` /
  `cctv:pause:{id}` flags). `docker-compose.yml` ships a
  `cctv-worker` service.

## Tests & tools

* `backend/tests/test_cctv_engine.py` — 19 engine/DB tests (probe,
  sampler, ByteTrack identity/occlusion/lost, end-to-end pipeline on a
  generated MP4 with a stub face service, repo CRUD/cascade/search,
  re-process wipe, error-message lifecycle, similarity round-trip).
  Run: `python -m pytest backend/tests -q`
* `scripts/load_test_cctv.py` — batch-upload soak test with throughput
  summary.
* `scripts/generate_test_video.py` — synthetic CCTV clip generator;
  `--face-image <jpg>` composites a real face (optionally scaled with
  `--face-size`) so the real RetinaFace/ArcFace pipeline can be
  exercised end to end.