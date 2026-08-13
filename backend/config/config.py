import os
from typing import List
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "THIRD EYE - AI-Based Criminal Identification System"
    VERSION: str = "1.1.0"
    API_V1_STR: str = "/api/v1"
    
    # Environment
    ENV: str = os.getenv("ENV", "development")
    DEBUG: bool = os.getenv("DEBUG", "True").lower() == "true"

    # =============================================================
    # AI Face Processing Engine (Sprint 3)
    # =============================================================
    # InsightFace model pack name (buffalo_l = RetinaFace + ArcFace w600k_r50)
    AI_FACE_MODEL_PACK: str = os.getenv("AI_FACE_MODEL_PACK", "buffalo_l")
    # Directory where InsightFace weights are cached (auto-downloaded on first use)
    AI_MODEL_ROOT: str = os.getenv("AI_MODEL_ROOT", os.path.abspath("ai_models"))
    # Detection input size (higher = more accurate on small faces, slower)
    AI_DET_SIZE: str = os.getenv("AI_DET_SIZE", "640")
    # Minimum face detection confidence (0.0 - 1.0)
    AI_DET_THRESHOLD: float = float(os.getenv("AI_DET_THRESHOLD", "0.5"))
    # Minimum face quality score to accept a face (0 - 100)
    AI_MIN_QUALITY_SCORE: float = float(os.getenv("AI_MIN_QUALITY_SCORE", "30"))
    # Whether to enforce single-face constraint on enrollment endpoints
    AI_ENFORCE_SINGLE_FACE: bool = os.getenv("AI_ENFORCE_SINGLE_FACE", "True").lower() == "true"
    # Face embedding dimensions (ArcFace w600k_r50 = 512)
    AI_EMBEDDING_DIM: int = int(os.getenv("AI_EMBEDDING_DIM", "512"))
    # Default similarity metric: cosine | euclidean
    AI_DEFAULT_METRIC: str = os.getenv("AI_DEFAULT_METRIC", "cosine")
    # Default similarity threshold (0-1) above which two faces match
    AI_SIMILARITY_THRESHOLD: float = float(os.getenv("AI_SIMILARITY_THRESHOLD", "0.55"))
    # Aligned face output resolution (InsightFace standard = 112x112)
    AI_ALIGN_SIZE: int = int(os.getenv("AI_ALIGN_SIZE", "112"))
    # In-memory cache size of the nearest-neighbour index
    AI_INDEX_CACHE_SIZE: int = int(os.getenv("AI_INDEX_CACHE_SIZE", "10000"))
    # Directory where extracted/cropped faces are persisted
    AI_FACE_OUTPUT_DIR: str = os.getenv("AI_FACE_OUTPUT_DIR", os.path.abspath("backend/ai_faces"))

    # =============================================================
    # Historical CCTV Analytics Engine (Sprint 4)
    # =============================================================
    # Root directory for uploaded videos
    CCTV_UPLOAD_DIR: str = os.getenv("CCTV_UPLOAD_DIR", os.path.abspath("backend/cctv_uploads"))
    # Root directory for extracted frames / faces / thumbnails
    CCTV_OUTPUT_DIR: str = os.getenv("CCTV_OUTPUT_DIR", os.path.abspath("backend/cctv_output"))
    # Max upload size per video (bytes)
    CCTV_MAX_VIDEO_BYTES: int = int(os.getenv("CCTV_MAX_VIDEO_BYTES", str(2 * 1024 * 1024 * 1024)))
    # Accepted video extensions
    CCTV_ALLOWED_EXTENSIONS: str = os.getenv("CCTV_ALLOWED_EXTENSIONS", "mp4,avi,mov,mkv")
    # Minimum/maximum duration (seconds) of an accepted video
    CCTV_MIN_DURATION_SECONDS: float = float(os.getenv("CCTV_MIN_DURATION_SECONDS", "1.0"))
    CCTV_MAX_DURATION_SECONDS: float = float(os.getenv("CCTV_MAX_DURATION_SECONDS", "7200"))
    # Minimum resolution (shortest edge, px)
    CCTV_MIN_VIDEO_RESOLUTION: int = int(os.getenv("CCTV_MIN_VIDEO_RESOLUTION", "320"))
    # Smart sampling: extract at most one frame every N seconds of footage
    CCTV_SAMPLING_INTERVAL: float = float(os.getenv("CCTV_SAMPLING_INTERVAL", "0.5"))
    # Frame differencing sensitivity for scene-change detection (0-1)
    CCTV_SCENE_CHANGE_THRESHOLD: float = float(os.getenv("CCTV_SCENE_CHANGE_THRESHOLD", "0.35"))
    # Face detection provider: insightface (RetinaFace) | none (metadata only)
    CCTV_DETECTION_PROVIDER: str = os.getenv("CCTV_DETECTION_PROVIDER", "insightface")
    # Minimum face quality score kept for a tracked person (0-100)
    CCTV_FACE_QUALITY_MIN: float = float(os.getenv("CCTV_FACE_QUALITY_MIN", "30"))
    # Minimum detector confidence for faces kept during video processing
    CCTV_FACE_CONFIDENCE_MIN: float = float(os.getenv("CCTV_FACE_CONFIDENCE_MIN", "0.45"))
    # Online tracking: max missed frames before a track is terminated
    CCTV_TRACK_MAX_MISSED: int = int(os.getenv("CCTV_TRACK_MAX_MISSED", "20"))
    # Online tracking: IoU gate for associating detections with tracks
    CCTV_TRACK_IOU_THRESHOLD: float = float(os.getenv("CCTV_TRACK_IOU_THRESHOLD", "0.35"))
    # Async processing backend: local | celery
    CCTV_PROCESSING_BACKEND: str = os.getenv("CCTV_PROCESSING_BACKEND", "local")
    # Celery broker / result backend (used when CCTV_PROCESSING_BACKEND=celery)
    CELERY_BROKER_URL: str = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    CELERY_RESULT_BACKEND: str = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")
    # Whether to persist extracted frame images to disk (jpg snapshots of sampled frames)
    CCTV_SAVE_FRAMES: bool = os.getenv("CCTV_SAVE_FRAMES", "True").lower() == "true"
    # URL prefix under which CCTV_OUTPUT_DIR is served by StaticFiles
    CCTV_OUTPUT_PREFIX: str = os.getenv("CCTV_OUTPUT_PREFIX", "/static/cctv")

    # =============================================================
    # Live Camera Monitoring Engine (Sprint 5)
    # =============================================================
    # Root directory for live snapshots (face crops + annotated frames)
    LIVE_OUTPUT_DIR: str = os.getenv("LIVE_OUTPUT_DIR", os.path.abspath("backend/live_output"))
    # URL prefix under which LIVE_OUTPUT_DIR is served by StaticFiles
    LIVE_OUTPUT_PREFIX: str = os.getenv("LIVE_OUTPUT_PREFIX", "/static/live")
    # Root directory for pre-recorded demo videos used by DEMO cameras
    LIVE_DEMO_DIR: str = os.getenv("LIVE_DEMO_DIR", os.path.abspath("backend/demo_media"))
    # Target capture FPS per camera (frame skipping is applied to reach it)
    LIVE_FPS_TARGET: int = int(os.getenv("LIVE_FPS_TARGET", "10"))
    # Minimum seconds between AI inference ticks per camera
    LIVE_INFERENCE_INTERVAL: float = float(os.getenv("LIVE_INFERENCE_INTERVAL", "0.4"))
    # Minimum face quality score (0-100) accepted for tracking/embedding
    LIVE_FACE_QUALITY_MIN: float = float(os.getenv("LIVE_FACE_QUALITY_MIN", "40"))
    # Minimum detector confidence for faces kept in the live pipeline
    LIVE_FACE_CONFIDENCE_MIN: float = float(os.getenv("LIVE_FACE_CONFIDENCE_MIN", "0.6"))
    # Online tracking: max missed frames before a track is terminated
    LIVE_TRACK_MAX_MISSED: int = int(os.getenv("LIVE_TRACK_MAX_MISSED", "30"))
    # Online tracking: IoU gate for detection-track association
    LIVE_TRACK_IOU_THRESHOLD: float = float(os.getenv("LIVE_TRACK_IOU_THRESHOLD", "0.35"))
    # Failure recovery: reconnect attempts before marking a camera OFFLINE
    LIVE_MAX_RETRIES: int = int(os.getenv("LIVE_MAX_RETRIES", "3"))
    # Failure recovery: seconds between reconnect attempts
    LIVE_RETRY_BACKOFF: float = float(os.getenv("LIVE_RETRY_BACKOFF", "2.0"))
    # Bounded frame buffer size per camera
    LIVE_MAX_BUFFER_FRAMES: int = int(os.getenv("LIVE_MAX_BUFFER_FRAMES", "4"))
    # Re-embed a track when its best-face quality improves by at least this delta
    LIVE_EMBED_QUALITY_DELTA: float = float(os.getenv("LIVE_EMBED_QUALITY_DELTA", "5.0"))
    # Minimum seconds between two embeddings of the same track
    LIVE_EMBED_COOLDOWN: float = float(os.getenv("LIVE_EMBED_COOLDOWN", "2.0"))
    # Similarity floor below which a match is recorded as no-match
    LIVE_MIN_MATCH: float = float(os.getenv("LIVE_MIN_MATCH", "0.55"))
    # Confidence band edges (candidate matches, never identity proof)
    LIVE_BAND_HIGH: float = float(os.getenv("LIVE_BAND_HIGH", "0.75"))
    LIVE_BAND_MEDIUM: float = float(os.getenv("LIVE_BAND_MEDIUM", "0.60"))
    # Consistent observations required before an alert is created
    LIVE_MIN_OBSERVATIONS: int = int(os.getenv("LIVE_MIN_OBSERVATIONS", "2"))
    # MJPEG stream frame rate served to the browser
    LIVE_STREAM_FPS: int = int(os.getenv("LIVE_STREAM_FPS", "10"))
    # WebSocket heartbeat interval in seconds
    LIVE_WS_HEARTBEAT: float = float(os.getenv("LIVE_WS_HEARTBEAT", "15.0"))
    # Cached reference-embedding index TTL (seconds)
    LIVE_EMBEDDING_CACHE_TTL: float = float(os.getenv("LIVE_EMBEDDING_CACHE_TTL", "30.0"))
    # Highest USB device index probed during discovery (0..N)
    LIVE_USB_MAX_INDEX: int = int(os.getenv("LIVE_USB_MAX_INDEX", "3"))
    # JPEG quality used when persisting live snapshots (0-100)
    LIVE_SNAPSHOT_QUALITY: int = int(os.getenv("LIVE_SNAPSHOT_QUALITY", "85"))
    # Draw bounding boxes / track ids / quality on the streamed frames
    LIVE_ANNOTATE_VIDEO: bool = os.getenv("LIVE_ANNOTATE_VIDEO", "True").lower() == "true"
    # Persist best-face snapshots per tracked person to disk
    LIVE_STORE_SNAPSHOTS: bool = os.getenv("LIVE_STORE_SNAPSHOTS", "True").lower() == "true"
    
    # JWT Auth Configuration
    SECRET_KEY: str = os.getenv("SECRET_KEY", "thirdeye_super_secret_jwt_key_2026_enterprise_secure_token_change_in_prod")
    REFRESH_SECRET_KEY: str = os.getenv("REFRESH_SECRET_KEY", "thirdeye_super_secret_refresh_jwt_key_2026_enterprise_secure_token")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    
    # Database Configuration (PostgreSQL default with SQLite fallback for instant standalone run)
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        "sqlite:///./third_eye.db"
    )
    
    # CORS Origins
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "*"
    ]
    
    class Config:
        case_sensitive = True

settings = Settings()
