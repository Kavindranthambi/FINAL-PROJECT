# THIRD EYE - REST API Specification (Sprint 3)

Base URL: `http://localhost:8000/api/v1`  
Swagger UI Documentation: `http://localhost:8000/docs`

---

## 1. Authentication Endpoints

### `POST /auth/login`
Authenticates user credentials and returns JWT access & refresh tokens.

**Request Body**:
```json
{
  "email": "investigator@thirdeye.gov",
  "password": "Investigator#2026"
}
```

**Response (200 OK)**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": 3,
    "username": "investigator",
    "email": "investigator@thirdeye.gov",
    "role": "Investigator",
    "is_active": true,
    "created_at": "2026-08-07T08:00:00Z",
    "updated_at": "2026-08-07T08:00:00Z"
  }
}
```

---

### `POST /auth/refresh`
Issues a new access token using a valid refresh token.

**Request Body**:
```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6..."
}
```

---

### `POST /auth/logout`
Revokes refresh token and logs out session.

**Header**: `Authorization: Bearer <access_token>`

**Request Body**:
```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6..."
}
```

---

### `POST /auth/forgot-password`
Dispatches password recovery token.

**Request Body**:
```json
{
  "email": "investigator@thirdeye.gov"
}
```

---

### `POST /auth/reset-password`
Resets password using valid authorization token.

**Request Body**:
```json
{
  "reset_token": "rst_123456789",
  "new_password": "NewSecurePassword#2026"
}
```

---

### `GET /auth/me`
Retrieves currently authenticated user profile.

**Header**: `Authorization: Bearer <access_token>`

---

## 2. Dashboard Endpoints

### `GET /dashboard`
Retrieves metrics for all 9 dashboard cards, weekly alert telemetry charts, and recent activity items.

**Header**: `Authorization: Bearer <access_token>`

**Response (200 OK)**:
```json
{
  "cards": [
    { "key": "total_criminals", "title": "Total Criminals", "value": 4820, ... },
    { "key": "total_cases", "title": "Total Cases", "value": 1240, ... },
    { "key": "todays_alerts", "title": "Today's Alerts", "value": 14, ... },
    { "key": "historical_cctv", "title": "Historical CCTV Videos", "value": 3560, ... },
    { "key": "live_cameras", "title": "Live Cameras", "value": 42, ... },
    { "key": "pending_reports", "title": "Pending Reports", "value": 7, ... },
    { "key": "recent_investigations", "title": "Recent Investigations", "value": 89, ... },
    { "key": "recent_matches", "title": "Recent Matches", "value": 28, ... },
    { "key": "recent_activities", "title": "Recent Activities", "value": 156, ... }
  ],
  "chart_data": { ... },
  "recent_activities": [ ... ]
}
```

---

### `GET /dashboard/activity`
Retrieves detailed security audit logs with pagination support.

**Header**: `Authorization: Bearer <access_token>`
**Query Parameter**: `limit` (default: 20)

---

## 3. Criminal Database Endpoints (Sprint 2)

### `POST /criminals`
Registers a new criminal record with auto-generated code `CRIM-2026-XXXX`.

### `GET /criminals`
Retrieves paginated criminal records with search, filter, and sorting.

### `GET /criminals/{id}`
Retrieves complete criminal dossier details including uploaded mugshots.

### `PUT /criminals/{id}`
Updates an existing criminal profile.

### `DELETE /criminals/{id}`
Deletes a criminal record and removes associated mugshots from storage.

### `POST /criminals/upload`
Uploads a mugshot or profile photo (`multipart/form-data`).

### `DELETE /criminals/image/{image_id}`
Deletes an image asset by ID.

### `GET /criminals/statistics`
Retrieves criminal registry metrics (Total Criminals, Most Wanted, Arrested, Active Cases, Crimes by Category).

### `POST /criminals/bulk`
Performs bulk deletion or status updates across multiple criminal IDs.

### `GET /categories` & `POST /categories`
Lists and creates offense categories.

---

## 4. AI Face Processing Endpoints (Sprint 3)

All endpoints require `Authorization: Bearer <access_token>` and an `Investigator`+ role.
Image uploads use `multipart/form-data` (JPEG, PNG, WEBP, BMP).

### `POST /face/detect`
Detects all faces, returns bounding boxes (dict `{x, y, width, height}`), confidence, 5 landmarks and quality scores.

**Form**: `file` (required), `min_confidence`, `include_quality` (default `true`), `return_base64` (default `false`)

**Response (200)**:
```json
{
  "success": true,
  "face_count": 1,
  "faces": [{
    "face_id": 0,
    "box": {"x": 374.6, "y": 81.5, "width": 233.3, "height": 350.4},
    "confidence": 0.89,
    "landmarks": [[430.1, 160.2], [560.3, 165.7], [490.9, 235.4], [430.5, 290.1], [555.2, 293.8]],
    "quality": {
      "score": 99.7, "blur_score": 99.5, "brightness": 128.2, "resolution": 233,
      "pose": {"yaw": 4.2, "pitch": -4.5, "roll": -1.0},
      "is_blurred": false, "is_occluded": false, "is_tiny": false, "is_low_light": false,
      "is_duplicate": false, "eyes_open_score": 100.0, "is_eyes_closed": false, "is_overlapping": false
    },
    "detection_model": "det_10g"
  }],
  "model_info": {"detector": "det_10g", "recognition": "w600k_r50", "device": "cpu"},
  "timings_ms": {"total_ms": 3791.2}
}
```

**Quality flags**: `is_eyes_closed` (both eyes appear closed — caps overall score at 40), `is_overlapping` (box overlaps another detected face > 50% IoU), `eyes_open_score` (0-100 gradient-energy heuristic).

### `POST /face/alignment`
Aligns every detected face (rotation/tilt/perspective correction) to a 112×112 frontal crop.

**Form**: `file` (required)

### `POST /face/preprocess`
Applies the reusable preprocessing pipeline and returns the processed image.

**Form**: `file` (required), `resize_max` (16-4096, longest-edge downscale), `equalize` (CLAHE), `color_correct` (gray-world WB), `denoise` (bilateral), `gamma` (0.1-5.0, 1.0 = no-op; <1 brightens, >1 darkens), `normalize` (scale to [0,1])

**Response (200)**:
```json
{
  "success": true,
  "input_size": {"width": 910, "height": 1137},
  "output_size": {"width": 910, "height": 1137},
  "dtype": "uint8",
  "params": {"resize_max": null, "equalize": true, "color_correct": false,
             "denoise": false, "gamma": 0.9, "normalize": false},
  "image_base64": "...",
  "timings_ms": {"total_ms": 293.3}
}
```

### `POST /face/embedding`
Generates 512-d L2-normalized ArcFace embeddings for every face.

**Form**: `file` (required), `min_quality`, `return_crops`

### `POST /face/compare`
Compares two faces (images or raw JSON embedding vectors) with cosine or euclidean metric.

**Form**: `file_a`/`file_b` (images) OR `embedding_a`/`embedding_b` (JSON arrays), `metric` (`cosine`|`euclidean`, default `cosine`), `threshold` (default 0.55)

**Response (200)**:
```json
{
  "success": true, "is_match": false,
  "similarity_score": -0.047, "distance": 1.046952, "confidence": 0.99,
  "metric": "cosine", "threshold": 0.55
}
```
`distance` = `1 - similarity_score` (cosine) or raw L2 norm (euclidean).

### `POST /face/index` *(201 Created)*
Enrolls a face embedding for a criminal. Enforces single-face, minimum quality, and duplicate checks.

**Form**: `criminal_id` (required), `file` (required), `image_id`, `min_quality`, `check_duplicates` (default `true`), `return_embedding`

### `GET /face/search`
Top-K nearest-neighbor search.

**Query**: `embedding` (JSON array) OR `criminal_id`, `top_k` (default 5), `metric`, `threshold`

### `POST /face/search`
Image-based top-K search.

**Form**: `file` (required), `top_k`, `metric`, `threshold`

**Response (200)**:
```json
{
  "success": true, "query_type": "image", "metric": "cosine", "threshold": 0.55,
  "total_scanned": 14,
  "hits": [{"id": 1, "criminal_id": 1, "image_id": null, "score": 1.0,
            "distance": 0.0, "is_match": true, "metadata": {}}],
  "timings_ms": {"total_ms": 752.1}
}
```

### `DELETE /face/delete`
Deletes an embedding record from DB + in-memory index (alias for `DELETE /face/index/{id}`).

**Query**: `embedding_id` (required). *(404 if missing)*

### `POST /face/quality`
Assesses blur, brightness, sharpness, resolution, pose and overall quality for each face.

### `POST /face/extract`
Crops every detected face, optionally saves to disk (`save_to_disk`, default `true`), returns crops + embeddings + saved paths.

### `GET /face/index`
Paginated listing of the embedding database.

**Query**: `criminal_id`, `page` (default 1), `size` (default 20)

### `GET /face/index/stats`
Index statistics: `total_embeddings`, `index_size`, `index_capacity`, `device`.

### `POST /face/index/rebuild`
Reloads the in-memory vector index from the database.

### `GET /face/index/{embedding_id}`
Fetches a single embedding record. *(404 if missing)*

### `DELETE /face/index/{embedding_id}`
Deletes an embedding record from DB + in-memory index. *(404 if missing)*

### `GET /face/status`
AI runtime status: device, ONNX Runtime providers, GPU availability, model pack.


