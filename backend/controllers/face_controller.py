"""
Face Processing API Controller (Sprint 3).

Exposes the reusable AI Face Processing Engine through REST. All
endpoints are authenticated (investigator+) and every response includes
processing timings, model metadata and quality scores.

Endpoints
--------
POST   /face/detect              - detect + quality all faces
POST   /face/alignment           - align faces (rotation/tilt/perspective)
POST   /face/preprocess          - resize/equalize/denoise/gamma/normalize
POST   /face/embedding           - generate 512-d ArcFace embeddings
POST   /face/compare             - similarity between two images/embeddings
POST   /face/index               - enroll an embedding for a criminal
GET    /face/search              - top-K nearest-neighbor search
POST   /face/search              - image-based nearest-neighbor search
POST   /face/quality             - quality assessment
POST   /face/extract             - extract + save face crops
GET    /face/index               - list index records
GET    /face/index/stats         - index statistics
POST   /face/index/rebuild       - rebuild in-memory index from DB
GET    /face/index/{id}          - fetch one index record
DELETE /face/index/{id}          - delete one index record
DELETE /face/delete              - delete embedding record by ID (alias)
GET    /face/status              - AI runtime status (GPU/CPU, providers)
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from backend.database.session import get_db
from backend.middleware.auth_middleware import require_investigator
from backend.models.user import User
from backend.services.face_engine_service import FaceEngineService

router = APIRouter(prefix="/face", tags=["AI Face Processing Engine"])


# ======================================================================
# POST /face/detect
# ======================================================================
@router.post("/detect", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Detect Faces with Quality Assessment",
             description="Detects single or multiple faces, returns bounding boxes, "
                         "confidence, landmarks and quality scores.")
def detect_faces(
    file: UploadFile = File(..., description="Image file (JPEG, PNG, WEBP, BMP)"),
    min_confidence: Optional[float] = Form(None, ge=0.0, le=1.0, description="Override minimum detection confidence"),
    include_quality: bool = Form(True, description="Compute quality metrics for each face"),
    return_base64: bool = Form(False, description="Include base64 face crops in the response"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.detect(
        file=file,
        min_confidence=min_confidence,
        include_quality=include_quality,
        return_base64=return_base64,
    )


# ======================================================================
# POST /face/alignment
# ======================================================================
@router.post("/alignment", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Align Detected Faces",
             description="Automatically aligns faces: corrects rotation, tilt and "
                         "perspective; returns normalized frontal crops.")
def align_faces(
    file: UploadFile = File(..., description="Image file"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.align(file)


# ======================================================================
# POST /face/preprocess
# ======================================================================
@router.post("/preprocess", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Preprocess Image",
             description="Applies the reusable preprocessing pipeline: resize, "
                         "histogram equalization (CLAHE), color correction, noise "
                         "reduction, gamma correction and normalization.")
def preprocess_image(
    file: UploadFile = File(..., description="Image file (JPEG, PNG, WEBP, BMP)"),
    resize_max: Optional[int] = Form(None, ge=16, le=4096, description="Downscale longest edge"),
    equalize: bool = Form(False, description="CLAHE histogram equalization"),
    color_correct: bool = Form(False, description="Gray-world white balance"),
    denoise: bool = Form(False, description="Bilateral noise reduction"),
    gamma: Optional[float] = Form(None, ge=0.1, le=5.0, description="Gamma value (1.0 = no-op)"),
    normalize: bool = Form(False, description="Scale pixels to [0, 1]"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.preprocess(
        file=file,
        resize_max=resize_max,
        equalize=equalize,
        color_correct=color_correct,
        denoise=denoise,
        gamma=gamma,
        normalize=normalize,
    )


# ======================================================================
# POST /face/embedding
# ======================================================================
@router.post("/embedding", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Generate Face Embeddings",
             description="Generates 512-dimensional ArcFace embeddings for every face "
                         "in the image (supports single + batch).")
def generate_embeddings(
    file: UploadFile = File(..., description="Image file"),
    min_quality: Optional[float] = Form(None, ge=0.0, le=100.0, description="Quality gate"),
    return_crops: bool = Form(False, description="Include base64 crops"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.embedding(file=file, min_quality=min_quality, return_crops=return_crops)


# ======================================================================
# POST /face/compare
# ======================================================================
@router.post("/compare", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Compare Two Faces",
             description="Compares two face images or two raw embedding vectors using "
                         "cosine similarity or euclidean distance with a configurable threshold.")
async def compare_faces(
    file_a: Optional[UploadFile] = File(None, description="First face image"),
    file_b: Optional[UploadFile] = File(None, description="Second face image"),
    embedding_a: Optional[str] = Form(None, description="First embedding vector as JSON array"),
    embedding_b: Optional[str] = Form(None, description="Second embedding vector as JSON array"),
    metric: str = Form("cosine", description="cosine | euclidean"),
    threshold: Optional[float] = Form(None, ge=0.0, description="Match threshold"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.compare(
        file_a=file_a,
        file_b=file_b,
        embedding_a=_parse_json_list(embedding_a, "embedding_a"),
        embedding_b=_parse_json_list(embedding_b, "embedding_b"),
        metric=metric,
        threshold=threshold,
    )


# ======================================================================
# POST /face/index
# ======================================================================
@router.post("/index", response_model=dict, status_code=status.HTTP_201_CREATED,
             summary="Enroll Face Embedding for Criminal",
             description="Generates an embedding from the uploaded image and stores it "
                         "in the embedding database for the given criminal. Enforces "
                         "single-face, minimum quality and duplicate checks.")
def index_face(
    criminal_id: int = Form(..., gt=0, description="Criminal record ID"),
    file: UploadFile = File(..., description="Frontal face image"),
    image_id: Optional[int] = Form(None, description="Criminal image row id (provenance)"),
    min_quality: Optional[float] = Form(None, ge=0.0, le=100.0, description="Quality gate override"),
    check_duplicates: bool = Form(True, description="Reject duplicates against existing enrollments"),
    return_embedding: bool = Form(False, description="Return the embedding vector"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.index_embedding(
        file=file,
        criminal_id=criminal_id,
        image_id=image_id,
        min_quality=min_quality,
        check_duplicates=check_duplicates,
        return_embedding=return_embedding,
    )


# ======================================================================
# GET /face/search
# ======================================================================
@router.get("/search", response_model=dict, status_code=status.HTTP_200_OK,
            summary="Search Embedding Index (Top-K)",
            description="Performs nearest-neighbor search against the embedding index. "
                        "Query by raw embedding vector (JSON), by criminal_id (uses their "
                        "best enrollment), or top-K scan.")
def search_index(
    embedding: Optional[str] = Query(None, description="Query embedding as JSON array"),
    criminal_id: Optional[int] = Query(None, description="Search similar faces to this criminal"),
    top_k: int = Query(5, ge=1, le=100, description="Number of nearest neighbors"),
    metric: str = Query("cosine", description="cosine | euclidean"),
    threshold: Optional[float] = Query(None, ge=0.0, description="Match threshold"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.search(
        file=None,
        embedding=_parse_json_list(embedding, "embedding"),
        criminal_id=criminal_id,
        image_id=None,
        top_k=top_k,
        metric=metric,
        threshold=threshold,
    )


# ======================================================================
# POST /face/search  (image-based search)
# ======================================================================
@router.post("/search", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Search Embedding Index by Image",
             description="Finds the top-K most similar faces in the index for a query image.")
def search_index_by_image(
    file: UploadFile = File(..., description="Query face image"),
    top_k: int = Form(5, ge=1, le=100, description="Number of nearest neighbors"),
    metric: str = Form("cosine", description="cosine | euclidean"),
    threshold: Optional[float] = Form(None, ge=0.0, description="Match threshold"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.search(
        file=file,
        embedding=None,
        criminal_id=None,
        image_id=None,
        top_k=top_k,
        metric=metric,
        threshold=threshold,
    )


# ======================================================================
# POST /face/quality
# ======================================================================
@router.post("/quality", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Assess Face Quality",
             description="Computes blur, brightness, sharpness, resolution, pose and "
                         "overall quality scores; flags blurred/occluded/tiny/low-light faces.")
def assess_quality(
    file: UploadFile = File(..., description="Image file"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.quality(file)


# ======================================================================
# POST /face/extract
# ======================================================================
@router.post("/extract", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Extract and Save Face Crops",
             description="Crops every detected face, saves it to local storage and "
                         "returns crops, quality, embeddings and saved paths.")
def extract_faces(
    file: UploadFile = File(..., description="Image file"),
    save_to_disk: bool = Form(True, description="Persist crops to local storage"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.extract(file=file, save_to_disk=save_to_disk)


# ======================================================================
# GET /face/index  (list)
# ======================================================================
@router.get("/index", response_model=dict, status_code=status.HTTP_200_OK,
            summary="List Index Records",
            description="Paginated listing of the embedding database.")
def list_index_records(
    criminal_id: Optional[int] = Query(None, description="Filter by criminal"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.list_index_records(criminal_id=criminal_id, page=page, size=size)


# ======================================================================
# GET /face/index/stats
# ======================================================================
@router.get("/index/stats", response_model=dict, status_code=status.HTTP_200_OK,
            summary="Index Statistics",
            description="Embedding counts, in-memory index size and runtime device.")
def index_stats(
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.index_stats()


# ======================================================================
# POST /face/index/rebuild
# ======================================================================
@router.post("/index/rebuild", response_model=dict, status_code=status.HTTP_200_OK,
             summary="Rebuild In-Memory Index",
             description="Reloads the in-memory nearest-neighbor index from the database.")
def rebuild_index(
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.rebuild_index()


# ======================================================================
# GET /face/index/{embedding_id}
# ======================================================================
@router.get("/index/{embedding_id}", response_model=dict, status_code=status.HTTP_200_OK,
            summary="Get Index Record",
            description="Fetch a single embedding record by ID.")
def get_index_record(
    embedding_id: int,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.get_index_record(embedding_id)


# ======================================================================
# DELETE /face/index/{embedding_id}
# ======================================================================
@router.delete("/index/{embedding_id}", response_model=dict, status_code=status.HTTP_200_OK,
               summary="Delete Index Record",
               description="Removes an embedding from the database and the in-memory index.")
def delete_index_record(
    embedding_id: int,
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.delete_index_record(embedding_id)


# ======================================================================
# DELETE /face/delete
# ======================================================================
@router.delete("/delete", response_model=dict, status_code=status.HTTP_200_OK,
               summary="Delete Embedding Record",
               description="Removes an embedding from the database and the in-memory "
                           "index (alias for DELETE /face/index/{id}).")
def delete_embedding(
    embedding_id: int = Query(..., gt=0, description="Embedding record ID"),
    current_user: User = Depends(require_investigator),
    db: Session = Depends(get_db),
):
    service = FaceEngineService(db)
    return service.delete_index_record(embedding_id)


# ======================================================================
# GET /face/status
# ======================================================================
@router.get("/status", response_model=dict, status_code=status.HTTP_200_OK,
            summary="AI Runtime Status",
            description="Reports ONNX Runtime version, available providers, GPU "
                        "availability and the active model pack.")
def face_status(
    current_user: User = Depends(require_investigator),
):
    from backend.ai.face_engine.models.model_manager import ModelManager
    manager = ModelManager.get_instance()
    report = manager.inference_device_report()
    return {
        "success": True,
        "status": "ready",
        "device": manager.device_name,
        "selected_providers": manager.providers,
        "available_providers": report["available_providers"],
        "model_pack": manager.model_pack,
        "onnxruntime_version": report["onnxruntime_version"],
        "gpu_available": report["gpu_available"],
    }


# ======================================================================
# Helper
# ======================================================================
def _parse_json_list(raw: Optional[str], field: str) -> Optional[List[float]]:
    if raw is None or raw.strip() == "":
        return None
    import json
    try:
        value = json.loads(raw)
        if not isinstance(value, list):
            raise ValueError("must be a JSON array")
        return [float(v) for v in value]
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        from backend.utils.exceptions import ValidationError
        raise ValidationError(f"Invalid JSON for '{field}': {exc}") from exc
