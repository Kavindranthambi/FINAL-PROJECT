# THIRD EYE - AI-Based Criminal Identification System

[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB.svg)](https://reactjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.2-blue.svg)](https://www.typescriptlang.org/)
[![TailwindCSS](https://img.shields.io/badge/TailwindCSS-3.4-38B2AC.svg)](https://tailwindcss.com/)
[![ONNX Runtime](https://img.shields.io/badge/ONNX%20Runtime-1.28-013243.svg)](https://onnxruntime.ai/)

An enterprise-grade, clean-architecture software system for biometric criminal identification, live CCTV stream tracking, and forensic investigation management.

---

## 🎯 Sprint 4 Objectives Completed (Historical CCTV Analytics)

- [x] **Upload & Validation**: mp4/avi/mov/mkv recordings up to 2 GB, streamed with sha256 de-duplication (409 on duplicate), ffprobe/OpenCV decodability probe, duration/resolution rules. Single and batch upload.
- [x] **Smart Frame Extraction**: adaptive sampling (every ~0.5 s) with hit-rate backoff, scene-change (histogram) and motion (temporal diff) fusion, keyframe caps, jpeg persistence.
- [x] **Detection & Quality Engine**: RetinaFace via reusable `face_engine`, quality assessment (blur/brightness/pose/resolution) with `is_tiny` + confidence gates before embedding.
- [x] **Person Tracking**: IoU-based ByteTrack (`backend/ai/cctv_engine/tracking/bytetrack.py`) with occlusion re-association, movement timeline, entry/exit timestamps, first/last frame — persisted per recording.
- [x] **Face Embedding & Storage**: best-face selection per track (largest + highest quality), ArcFace 512-d vectors in `historical_embeddings` with `is_best` flags.
- [x] **Historical Face Search**: query by photo/embedding with time-range, camera and quality filters; top-K cosine similarity across all processed recordings.
- [x] **Task Manager**: in-process thread pool (default) or Celery/Redis worker (`docker-compose up cctv-worker`); pause/resume/cancel via Redis control flags.
- [x] **REST API** (`/api/v1/cctv/*`, 14 routes, `require_investigator` role): videos CRUD + streaming, frames, tracks, faces, embeddings, search, analytics, controls.
- [x] **Frontend**: Historical CCTV page (upload/batch upload, polling progress, pause/resume/cancel, status filtering, stats strip) and Recording detail page (timeline video player synced with sampled frames, movement timelines, face gallery, similarity search).
- [x] **Automated Tests**: 19 engine/repository/end-to-end tests (synthetic OpenCV videos + stub face model), full application suite green. See [`docs/sprint4_historical_cctv.md`](file:///d:/THIRD%20EYE/docs/sprint4_historical_cctv.md).

---

## 🎯 Sprint 3 Objectives Completed

- [x] **Reusable AI Face Processing Engine** (`backend/ai/face_engine/`): detection (RetinaFace), alignment (similarity-transform), quality assessment (blur/brightness/resolution/pose/occlusion/closed-eyes/overlap), embedding (ArcFace 512-d), similarity engine, preprocessing (resize/CLAHE/white-balance/denoise/gamma), and an in-memory vector index.
- [x] **Auto-downloading Pretrained Models**: InsightFace `buffalo_l` pack (RetinaFace `det_10g` + ArcFace `w600k_r50`) downloaded on first run into `ai_models/models/`; CUDA used when available, CPU fallback otherwise.
- [x] **Embedding Database**: `face_embeddings` (512-d vectors as JSON) + `embedding_metadata` (quality, pose, duplicate flags) + `processing_logs` (audit trail of every AI run) tables with repository layers.
- [x] **19 Face APIs** (`/api/v1/face/*`): detect, alignment, preprocess, embedding, compare, quality, extract, index (enroll), search (top-K by image / embedding / criminal), index listing/stats/rebuild, get/delete record, delete, runtime status.
- [x] **Production Safeguards**: single-face enforcement, quality gates (AI_ENFORCE_SINGLE_FACE, AI_MIN_QUALITY_SCORE), duplicate detection at enrollment, magic-byte + file-size + resolution + aspect-ratio validation, full error taxonomy (404/409/422/503), lazy model loading with CUDA→CPU fallback, best-effort processing audit logs.
- [x] **Automated Test Suite**: 148 tests covering validation, similarity (incl. distance), quality (incl. closed-eye/overlap), gamma preprocessing, alignment, geometry, vector index, image utils, face service, embedding + processing-log repositories and the full API stack (with a fake AI layer).

---

## 📂 Project Structure

- [x] **Clean Software Architecture**: Layered design (Controllers, Services, Repositories, Schemas, ORM Models, Middleware).
- [x] **User Authentication & RBAC**: JWT Access Tokens, Refresh Tokens, Password Hashing (`bcrypt`), Password Recovery, Session Management, Role-Based Access Control (`Super Admin`, `Admin`, `Investigator`).
- [x] **Enterprise Security Dashboard**: Modern dark-themed React + TypeScript UI featuring glassmorphism and real-time operational indicators.
- [x] **All 9 Required Dashboard Cards**:
  1. Total Criminals
  2. Total Cases
  3. Today's Alerts
  4. Historical CCTV Videos
  5. Live Cameras
  6. Pending Reports
  7. Recent Investigations
  8. Recent Matches
  9. Recent Activities
- [x] **Sidebar Module Links**: Dashboard, Witness Module, Historical CCTV, Live Camera, Criminal Database, Reports, Analytics, Settings, Logout.
- [x] **Header Navigation**: Search bar, Notification Bell & Drawer, Dark Mode toggle, Profile dropdown.
- [x] **Database Schemas & Seeder**: Users, Roles, Permissions, RolePermissions, ActivityLogs, RefreshTokens. Auto-seeded initial default accounts.
- [x] **API & Architecture Documentation**: Swagger OpenAPI UI (`/docs`), `docs/architecture.md`, `docs/api_documentation.md`.

---

## 📂 Project Structure

```
THIRD EYE/
├── backend/
│   ├── ai/face_engine/     # Reusable AI engine (Sprint 3)
│   │   ├── models/         # Dataclasses + ModelManager (lazy load, GPU→CPU)
│   │   ├── detection/      # RetinaFace detector (+ YOLO stub) & factory
│   │   ├── alignment/      # Similarity-transform aligner (112px template)
│   │   ├── quality/        # Blur/brightness/resolution/pose/occlusion scoring
│   │   ├── embedding/      # ArcFace 512-d generator
│   │   ├── similarity/     # Cosine/Euclidean engine + thresholds
│   │   ├── preprocessing/  # Resize/CLAHE/gray-world/bilateral/normalize
│   │   ├── index/          # Thread-safe in-memory vector index (top-K)
│   │   ├── services/       # FaceService pipeline (decode→detect→align→embed)
│   │   └── utils/          # Image IO, geometry (IoU/NMS), timing helpers
│   ├── ai/cctv_engine/     # Historical CCTV pipeline (Sprint 4)
│   │   ├── probe/          # ffprobe/OpenCV container & codec validation
│   │   ├── sampling/       # Smart frame sampler (scene-change + motion)
│   │   ├── tracking/       # ByteTrack person tracker (IoU, occlusion)
│   │   ├── services/       # cctv_pipeline (probe→sample→detect→track→best-face→embed→persist)
│   │   ├── face_search/    # FaceSearchService (top-K across recordings)
│   │   ├── tasks/          # VideoTaskManager (local) + PipelineControl
│   │   └── utils/          # Video IO, static URL helpers, constants
│   ├── config/             # App settings & env loading (AI_*, CCTV_* settings)
│   ├── controllers/        # API endpoints (Auth, Dashboard, Face, CCTV)
│   ├── database/           # SQLAlchemy engine & session setup
│   ├── middleware/         # Auth JWT & Centralized Exception Handlers
│   ├── models/             # ORM entities (User, Role, ..., CCTVVideo, TrackedPersonRecord)
│   ├── repositories/       # Abstract & Concrete Repository Pattern implementations
│   ├── routes/             # API v1 router assembly
│   ├── schemas/            # Pydantic v2 validation models
│   ├── services/           # Core business logic (AuthService, FaceEngineService, CCTVService)
│   ├── tasks/              # Celery app & video task definitions
│   ├── utils/              # Logger, security, exceptions & AI error taxonomy
│   ├── Dockerfile
│   ├── main.py             # FastAPI application entrypoint
│   └── requirements.txt
├── ai_models/              # Auto-downloaded InsightFace models (buffalo_l)
├── database/
│   └── seed.py             # Database initialization & default user seeder
├── frontend/
│   ├── src/
│   │   ├── components/ # Header, Sidebar, StatCards, ActivityTable, Skeletons
│   │   ├── pages/      # Login, Dashboard, Criminal Database, Historical CCTV, Live Camera, ...
│   │   ├── services/   # Axios client, Auth API, Dashboard API, CCTV API
│   │   ├── store/      # Zustand auth & theme state stores
│   │   └── types/      # TypeScript interfaces
│   ├── Dockerfile
│   ├── package.json
│   ├── tailwind.config.js
│   └── vite.config.ts
├── shared/             # Shared constants & TypeScript contracts
├── scripts/            # Load test + synthetic CCTV video generators
├── tests/              # Pytest suite (unit + API with fake AI layer)
├── docs/               # Architecture & API documentation
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 🔑 Default Login Credentials (Auto-Seeded)

| Role | Email | Password |
|---|---|---|
| **Investigator** | `investigator@thirdeye.gov` | `Investigator#2026` |
| **Admin** | `admin@thirdeye.gov` | `Admin#2026` |
| **Super Admin** | `superadmin@thirdeye.gov` | `SuperAdmin#2026` |

---

## 🚀 Quick Start Guide

### Option 1: Run Backend & Frontend Locally

#### 1. Backend Setup (FastAPI)
```bash
# Navigate to workspace root
cd "d:\THIRD EYE"

# Install Python dependencies
pip install -r backend/requirements.txt

# Run the FastAPI server (Auto seeds database, auto-downloads AI models on first use)
python -m uvicorn backend.main:app --reload --port 8000
```
- API Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`
- AI Runtime Status: `GET http://localhost:8000/api/v1/face/status` (auth required)
- Models are downloaded automatically to `ai_models/models/buffalo_l/` on first face call (requires internet on first run).

#### 2. Frontend Setup (React + Vite)
```bash
# Navigate to frontend directory
cd frontend

# Install Node dependencies
npm install

# Start development server
npm run dev
```
- Frontend UI: `http://localhost:5173`

---

### Option 2: Run with Docker Compose

```bash
docker-compose up --build
```

---

## 🧪 Running Tests

```bash
python -m pytest tests -q
```

The suite runs the full application stack (auth, dashboard, criminals, face engine, CCTV engine) with fake AI layers and synthetic videos. Spring 4 adds 19 tests for the CCTV pipeline (probe, sampler, ByteTrack, end-to-end processing, repository CRUD/cascade, similarity search). Optionally run the CCTV worker in Celery mode: `celery -A backend.tasks.celery_app worker --loglevel=info -Q cctv`.

---

## 🤖 AI Configuration (`.env`)

| Variable | Default | Description |
|---|---|---|
| `AI_MODEL_PACK` | `buffalo_l` | InsightFace model pack |
| `AI_MODEL_ROOT` | `ai_models` | Model download directory |
| `AI_DET_SIZE` | `640` | Detector input size |
| `AI_DET_THRESHOLD` | `0.5` | Minimum detection confidence |
| `AI_MIN_QUALITY_SCORE` | `30` | Enrollment quality gate (0-100) |
| `AI_ENFORCE_SINGLE_FACE` | `True` | Reject images with multiple faces |
| `AI_EMBEDDING_DIM` | `512` | Embedding vector dimension |
| `AI_DEFAULT_METRIC` | `cosine` | Similarity metric |
| `AI_SIMILARITY_THRESHOLD` | `0.55` | Match threshold |
| `AI_ALIGN_SIZE` | `112` | Aligned face crop size |
| `AI_INDEX_CACHE_SIZE` | `10000` | In-memory index capacity |
| `AI_FACE_OUTPUT_DIR` | `backend/ai_faces` | Extracted crop storage |

## 🎥 CCTV Configuration (`.env`)

| Variable | Default | Description |
|---|---|---|
| `CCTV_OUTPUT_DIR` | `backend/media/cctv` | Extracted frames & face crops |
| `CCTV_OUTPUT_PREFIX` | `/static/cctv` | Static URL prefix for extracted media |
| `CCTV_ALLOWED_EXTENSIONS` | `mp4,avi,mov,mkv` | Upload file formats |
| `CCTV_MAX_FILE_SIZE` | `2147483648` | Max upload size (2 GB) |
| `CCTV_SAMPLING_INTERVAL` | `0.5` | Frame sampling interval (seconds) |
| `CCTV_SCENE_CHANGE_THRESHOLD` | `0.35` | Histogram-correlation cut threshold |
| `CCTV_MOTION_THRESHOLD` | `0.08` | Temporal-diff motion threshold |
| `CCTV_FACE_QUALITY_MIN` | `40` | Minimum face quality score to embed |
| `CCTV_FACE_CONFIDENCE_MIN` | `0.6` | Minimum face detection confidence |
| `CCTV_WORKERS` | `1` | Local processing thread count |
| `CCTV_WORKER_MODE` | `local` | `local` (thread) or `celery` (Redis) |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Celery/Redis broker |

---

## 📄 API Documentation
Interactive OpenAPI (Swagger) documentation is available at `http://localhost:8000/docs`.  
Detailed markdown specifications can be found in [`docs/api_documentation.md`](file:///d:/THIRD%20EYE/docs/api_documentation.md) and [`docs/architecture.md`](file:///d:/THIRD%20EYE/docs/architecture.md).
