"""Pydantic schemas for the AI Face Processing API (Sprint 3)."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# ----------------------------------------------------------------------
# Primitives
# ----------------------------------------------------------------------
class FaceBoxSchema(BaseModel):
    x: float = Field(..., description="Top-left X in image pixels")
    y: float = Field(..., description="Top-left Y in image pixels")
    width: float = Field(..., description="Box width in pixels")
    height: float = Field(..., description="Box height in pixels")


class PoseAnglesSchema(BaseModel):
    yaw: float = Field(0.0, description="Head yaw in degrees (positive = right)")
    pitch: float = Field(0.0, description="Head pitch in degrees")
    roll: float = Field(0.0, description="Head roll in degrees")


class FaceQualitySchema(BaseModel):
    score: float = Field(..., description="Overall quality score 0-100")
    blur_score: float = Field(..., description="Sharpness score 0-100 (100 = sharp)")
    sharpness: float = Field(..., description="Raw variance-of-Laplacian")
    brightness: float = Field(..., description="Mean luminance 0-255")
    brightness_score: float = Field(..., description="Brightness score 0-100")
    resolution: int = Field(..., description="Min crop edge in pixels")
    resolution_score: float = Field(..., description="Resolution score 0-100")
    pose: PoseAnglesSchema = Field(..., description="Estimated head pose")
    pose_score: float = Field(..., description="Pose score 0-100 (100 = frontal)")
    detection_confidence: float = Field(..., description="Detector confidence 0-1")
    detection_score: float = Field(..., description="Detection score 0-100")
    is_occluded: bool = Field(False, description="Occlusion heuristic flag")
    is_tiny: bool = Field(False, description="Below minimum resolution")
    is_low_light: bool = Field(False, description="Extreme darkness flag")
    is_blurred: bool = Field(False, description="Below sharpness floor")
    is_duplicate: bool = Field(False, description="Matches an existing enrollment")
    eyes_open_score: float = Field(100.0, description="Eye-openness 0-100 (100 = clearly open)")
    is_eyes_closed: bool = Field(False, description="Both eyes appear closed")
    is_overlapping: bool = Field(False, description="Overlaps another detected face")


class FaceDetectionSchema(BaseModel):
    face_id: int = Field(..., description="Index of the face within the image")
    box: FaceBoxSchema = Field(..., description="Bounding box")
    confidence: float = Field(..., description="Detection confidence 0-1")
    landmarks: List[List[float]] = Field(..., description="5 landmarks: [left eye, right eye, nose, mouth L, mouth R]")
    quality: Optional[FaceQualitySchema] = Field(None, description="Quality report when requested")
    detection_model: str = Field(..., description="Detector identifier")


class AlignedFaceSchema(BaseModel):
    face_id: int
    size: int = Field(..., description="Aligned crop size (square)")
    image_base64: Optional[str] = Field(None, description="Base64-encoded aligned crop (JPG)")
    transform: List[List[float]] = Field(..., description="2x3 similarity transform used")


class EmbeddingSchema(BaseModel):
    face_id: int
    dimension: int = Field(512, description="Embedding dimension")
    model_name: str = Field(..., description="Recognition model identifier")
    vector: List[float] = Field(..., description="L2-normalized embedding vector")


class ModelInfoSchema(BaseModel):
    detector: str
    recognition: str
    device: str


class TimingSchema(BaseModel):
    total_ms: float = Field(..., description="Total processing time in ms")


class ProcessedFaceSchema(BaseModel):
    """A single face fully processed through detect -> align -> quality -> embed."""
    face_id: int
    box: FaceBoxSchema
    confidence: float
    landmarks: List[List[float]]
    quality: FaceQualitySchema
    embedding: Optional[EmbeddingSchema] = None
    crop_base64: Optional[str] = Field(None, description="Base64-encoded face crop (JPG)")


# ----------------------------------------------------------------------
# Request models
# ----------------------------------------------------------------------
class CompareRequest(BaseModel):
    """Compare two face images or two raw embedding vectors."""
    metric: str = Field("cosine", description="cosine | euclidean")
    threshold: Optional[float] = Field(None, description="Match threshold (metric-specific default when omitted)")
    embedding_a: Optional[List[float]] = Field(None, description="Embedding vector A (alternative to image)")
    embedding_b: Optional[List[float]] = Field(None, description="Embedding vector B (alternative to image)")


class EmbeddingRequest(BaseModel):
    metric: str = Field("cosine")
    threshold: Optional[float] = None


class IndexRequest(BaseModel):
    criminal_id: int = Field(..., gt=0, description="Criminal record to enroll")
    image_id: Optional[int] = Field(None, description="Criminal image row id (provenance)")
    min_quality: Optional[float] = Field(None, ge=0, le=100, description="Quality gate; defaults to server config")
    check_duplicates: bool = Field(True, description="Reject embeddings matching existing enrollments")
    return_embedding: bool = Field(False, description="Include the embedding vector in the response")


# ----------------------------------------------------------------------
# Response models
# ----------------------------------------------------------------------
class ImageSizeSchema(BaseModel):
    width: int
    height: int


class DetectResponse(BaseModel):
    success: bool = True
    image_size: ImageSizeSchema
    face_count: int
    faces: List[FaceDetectionSchema]
    model_info: ModelInfoSchema
    timings_ms: TimingSchema


class AlignmentResponse(BaseModel):
    success: bool = True
    face_count: int
    aligned_faces: List[AlignedFaceSchema]
    model_info: ModelInfoSchema
    timings_ms: TimingSchema


class EmbeddingResponse(BaseModel):
    success: bool = True
    face_count: int
    embeddings: List[EmbeddingSchema]
    model_info: ModelInfoSchema
    timings_ms: TimingSchema


class QualityResponse(BaseModel):
    success: bool = True
    face_count: int
    faces: List[FaceDetectionSchema]
    model_info: ModelInfoSchema
    timings_ms: TimingSchema


class CompareResponse(BaseModel):
    success: bool = True
    metric: str
    threshold: float
    similarity_score: float = Field(..., description="0-1 (higher = more similar)")
    confidence: float = Field(..., description="0-1 confidence in the match decision")
    is_match: bool
    embedding_a_model: Optional[str] = None
    embedding_b_model: Optional[str] = None


class IndexedEmbeddingResponse(BaseModel):
    success: bool = True
    id: int
    criminal_id: int
    image_id: Optional[int]
    model_name: str
    created_at: datetime
    quality: Optional[FaceQualitySchema] = None
    is_duplicate: bool = False
    embedding: Optional[EmbeddingSchema] = None


class SearchHitSchema(BaseModel):
    id: int = Field(..., description="face_embeddings row id")
    criminal_id: int
    image_id: Optional[int]
    score: float = Field(..., description="Similarity score 0-1")
    is_match: bool = Field(..., description="Score passed the threshold")
    metadata: dict = Field(default_factory=dict, description="Enrollment quality metadata")


class SearchResponse(BaseModel):
    success: bool = True
    query_type: str = Field(..., description="embedding | criminal | image")
    metric: str
    threshold: float
    total_scanned: int
    hits: List[SearchHitSchema]
    timings_ms: TimingSchema


class IndexStatsResponse(BaseModel):
    success: bool = True
    total_embeddings: int
    index_size: int
    index_capacity: int
    model_name: Optional[str] = None
    device: str


class IndexRecordResponse(BaseModel):
    success: bool = True
    id: int
    criminal_id: int
    image_id: Optional[int]
    model_name: str
    created_at: datetime
    metadata: dict = Field(default_factory=dict)


class FaceStatusResponse(BaseModel):
    success: bool = True
    status: str
    device: str
    selected_providers: List[str] = Field(default_factory=list)
    available_providers: List[str] = Field(default_factory=list)
    model_pack: str
    onnxruntime_version: str
    gpu_available: bool


class ExtractResponse(BaseModel):
    success: bool = True
    face_count: int
    faces: List[ProcessedFaceSchema]
    saved_paths: List[str]
    model_info: ModelInfoSchema
    timings_ms: TimingSchema
