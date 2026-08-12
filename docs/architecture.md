# THIRD EYE - Architecture & Software Design Specification (Sprint 3)

## System Overview
**Third Eye** is an enterprise AI-Based Criminal Identification System built with clean architecture, SOLID principles, and strict separation of concerns.

Sprint 1 established the complete foundation: Authentication, Security Infrastructure, Database Schemas, Role-Based Access Control (RBAC), and the Investigator Dashboard. Sprint 3 adds the reusable **AI Face Processing Engine**: detection, alignment, quality assessment, ArcFace embeddings, similarity scoring, and an embedding database + in-memory vector index, all exposed through 17 authenticated REST endpoints.

---

## Architectural Layers

```
+-------------------------------------------------------------------+
|                        Frontend Layer                             |
|    React 18 + TypeScript + Vite + TailwindCSS + Zustand + React Query |
+-------------------------------------------------------------------+
                                  |  HTTP / REST (JSON)
                                  v
+-------------------------------------------------------------------+
|                         FastAPI Server                            |
|  - Middleware: CORS, Auth (JWT), Centralized Exception Handling   |
|  - Routers / Controllers: AuthController, DashboardController,    |
|                           FaceController                          |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                         Service Layer                             |
|  - AuthService (Token rotation, Hash verification, Session logs)  |
|  - DashboardService (Metric aggregation, Telemetry computation)   |
|  - FaceEngineService (AI + DB + index orchestration, pipeline)    |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                       Repository Layer                            |
|  - BaseRepository (Generic CRUD abstraction)                      |
|  - UserRepository, ActivityRepository, TokenRepository            |
|  - EmbeddingRepository (face_embeddings + embedding_metadata)     |
+-------------------------------------------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                     Database Persistence                          |
|  - SQLAlchemy 2.0 ORM + PostgreSQL / SQLite fallback              |
|  - Tables: Users, Roles, Permissions, ActivityLogs, RefreshTokens |
|  - Tables: FaceEmbeddings, EmbeddingMetadata, ProcessingLogs      |
+-------------------------------------------------------------------+
```

---

## AI Face Processing Engine (`backend/ai/face_engine/`)

A reusable, framework-agnostic engine isolated from the FastAPI app layer so future CCTV / Live / Witness modules can reuse it directly.

```
+------------------+     +------------------+     +------------------+
|   Detection      | --> |   Alignment      | --> |  Embedding       |
|   RetinaFace     |     |  Similarity Tx   |     |  ArcFace w600k   |
|   (det_10g)      |     |  112px template  |     |  (512-d, L2-norm)|
+------------------+     +------------------+     +------------------+
        |                        |                          |
        v                        v                          v
+------------------+     +------------------+     +------------------+
|  Quality         |     | Preprocessing    |     |  Similarity      |
|  blur/bright/    |     |  resize/CLAHE/   |     |  cosine/euclid    |
|  resolution/pose |     |  gray-world      |     |  + thresholds     |
+------------------+     +------------------+     +------------------+
                              |                            |
                              v                            v
+-------------------------------------------------------------------+
|                     In-Memory Vector Index                        |
|   Thread-safe (RLock) numpy matrix, top-K search, insert/delete/  |
|   update/rebuild, exclude-ids, per-entry metadata                  |
+-------------------------------------------------------------------+
                              ^
                              | loaded from / persisted to
+-------------------------------------------------------------------+
|                     Embedding Database                            |
|   face_embeddings (id, criminal_id, image_id, vector JSON,        |
|   model_name, created_at) + embedding_metadata (quality, pose,    |
|   flags 1:1)                                                       |
+-------------------------------------------------------------------+
```

**ModelManager** lazily loads the InsightFace `buffalo_l` pack (RetinaFace `det_10g` + ArcFace `w600k_r50`) on first use, selects ONNX Runtime providers (CUDA when available, CPU fallback), and downloads models to `ai_models/models/` automatically.

**FaceService pipeline**: decode → validate (magic bytes, file size, resolution, aspect ratio) → detect → sort by confidence → (enforce single face) → align → quality assess (blur/brightness/resolution/pose/occlusion/closed-eyes/overlap) → embed → (duplicate check) → crop/save.

**Audit trail**: every pipeline invocation is written best-effort to the `processing_logs` table (endpoint, image size, face count, quality, models, device, latency) so future CCTV / Live / Witness modules are auditable out of the box.

**Error taxonomy** (`backend/utils/exceptions.py`): `AIPipelineError`, `InvalidImageError` (400), `UnsupportedFormatError` (400), `CorruptedImageError` (400), `NoFaceFoundError` (404), `EmbeddingNotFoundError` (404), `MultipleFacesError` (409), `LowQualityImageError` (422), `ModelLoadError` (503).

---

## Database ER Diagram

```
+------------------+         +--------------------+         +-----------------------+
|      Roles       |         |        Users       |         |     ActivityLogs      |
+------------------+         +--------------------+         +-----------------------+
| PK id            |<-------1| PK id              |<-------1| PK id                 |
|    role_name     |         |    username        |         | FK user_id            |
|    description   |         |    email           |         |    action             |
+------------------+         |    password_hash   |         |    ip_address         |
                             | FK role_id         |         |    user_agent         |
                             |    is_active       |         |    details            |
                             |    created_at      |         |    timestamp          |
                             +--------------------+         +-----------------------+
                                      |
                                      | 1
                                      v *
                             +--------------------+
                             |   RefreshTokens    |
                             +--------------------+
                             | PK id              |
                             | FK user_id         |
                             |    token           |
                             |    expires_at      |
                             |    revoked         |
                             +--------------------+
```

---

## Security & Authentication Flow

1. **User Authentication (`/api/v1/auth/login`)**:
   - User inputs email & password.
   - `AuthService` verifies credentials using `bcrypt`.
   - Generates a short-lived Access Token (JWT, 60m expiry) and a Refresh Token (JWT, 7d expiry).
   - Refresh token is persisted in database `refresh_tokens` table for revocation tracking.
   - Generates audit log in `activity_logs`.

2. **Access Token Verification**:
   - Frontend Axios client automatically injects `Authorization: Bearer <access_token>`.
   - FastAPI `get_current_user` middleware validates token signature, expiration, and user active status.

3. **Token Refresh (`/api/v1/auth/refresh`)**:
   - On 401 response, Axios interceptor sends refresh token to `/refresh`.
   - Server checks DB for revoked status and expiry before returning a fresh access token.

4. **Role-Based Access Control (RBAC)**:
   - System Roles: `Super Admin`, `Admin`, `Investigator`.
   - Endpoints protected using `RoleChecker(["Super Admin", "Admin", "Investigator"])`.
