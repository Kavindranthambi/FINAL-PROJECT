"""
FaceEngineService - application-layer facade connecting the reusable AI
Face Engine to the persistence layer (embedding database + index).

Every face API endpoint is served through this service, which:
* validates input (validators)          -> security
* orchestrates FaceService               -> reusable AI engine
* persists embeddings + quality metadata -> repository pattern
* maintains the in-memory FaceIndex      -> top-K search
* logs processing/inference time, models, image size, quality score
"""
from __future__ import annotations

import base64
import json
from typing import List, Optional, Tuple

import numpy as np
from fastapi import UploadFile
from sqlalchemy.orm import Session

from backend.ai.face_engine.index.vector_index import FaceIndex
from backend.ai.face_engine.models.model_manager import ModelManager
from backend.ai.face_engine.models.schemas import (
    ComparisonResult,
    FaceEmbedding,
    FaceIndexEntry,
    FaceQuality,
    SearchResult,
)
from backend.ai.face_engine.services.face_service import FaceService
from backend.ai.face_engine.utils.timing import Timer
from backend.config.config import settings
from backend.repositories.embedding_repository import EmbeddingRepository
from backend.repositories.processing_log_repository import ProcessingLogRepository
from backend.utils.exceptions import (
    EmbeddingNotFoundError,
    InvalidImageError,
    NoFaceFoundError,
    ValidationError,
)
from backend.utils.logger import logger
from backend.validators.image_validator import validate_upload_file


class FaceEngineService:
    """Application service: AI engine + embedding database integration."""

    def __init__(self, db: Session, face_service: Optional[FaceService] = None):
        self.db = db
        self.face_service = face_service or FaceService()
        self.embedding_repo = EmbeddingRepository(db)
        self.processing_log_repo = ProcessingLogRepository(db)
        self._index = FaceIndex()

    # ==================================================================
    # Index lifecycle (lazy, DB-backed)
    # ==================================================================
    def _ensure_index_loaded(self) -> FaceIndex:
        if self._index.size == 0 and self.embedding_repo.count_all() > 0:
            entries = self.embedding_repo.get_all_entries()
            self._index.rebuild(entries)
            logger.info("Face index loaded from DB | entries=%d", len(entries))
        return self._index

    def rebuild_index(self) -> dict:
        entries = self.embedding_repo.get_all_entries()
        self._index.rebuild(entries)
        return {
            "success": True,
            "index_size": self._index.size,
            "index_capacity": self._index.capacity,
        }

    def index_stats(self) -> dict:
        index = self._ensure_index_loaded()
        return {
            "success": True,
            "total_embeddings": self.embedding_repo.count_all(),
            "index_size": index.size,
            "index_capacity": index.capacity,
            "device": ModelManager.get_instance().device_name,
        }

    # ==================================================================
    # Detection
    # ==================================================================
    def detect(
        self,
        file: UploadFile,
        min_confidence: Optional[float] = None,
        include_quality: bool = True,
        return_base64: bool = False,
    ) -> dict:
        validate_upload_file(file)
        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        detections = self.face_service.detect_faces(image, min_confidence=min_confidence)
        qualities: List[FaceQuality] = []
        if include_quality and detections:
            aligned = self.face_service.align_faces(image, detections)
            qualities = self.face_service.assess_quality_batch(image, detections, aligned)

        timer.stop()
        self._log_pipeline("detect", image, detections, qualities, timer, file)
        self._persist_log("detect", timer, image, detections, qualities)

        faces = []
        for i, det in enumerate(detections):
            item = self._detection_dict(det, qualities[i] if qualities else None)
            if return_base64 and detections:
                crop = self.face_service.crop_face(image, det)
                item["crop_base64"] = self._b64(crop)
            faces.append(item)

        return {
            "success": True,
            "image_size": {"width": image.shape[1], "height": image.shape[0]},
            "face_count": len(faces),
            "faces": faces,
            "model_info": self._model_info(),
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Alignment
    # ==================================================================
    def align(self, file: UploadFile) -> dict:
        validate_upload_file(file)
        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        detections = self.face_service.detect_faces(image)
        aligned_faces = self.face_service.align_faces(image, detections)
        timer.stop()

        items = []
        for det, aligned in zip(detections, aligned_faces):
            items.append({
                "face_id": det.face_id,
                "size": aligned.image.shape[0],
                "image_base64": self._b64(aligned.image),
                "transform": aligned.transform_matrix.tolist(),
            })

        logger.info(
            "api.face.align | image=%dx%d | faces=%d | model=%s | total=%.2fms",
            image.shape[1], image.shape[0], len(items),
            self.face_service.detector.model_name, timer.elapsed_ms,
        )
        self._persist_log("align", timer, image, detections)
        return {
            "success": True,
            "face_count": len(items),
            "aligned_faces": items,
            "model_info": self._model_info(),
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Embedding
    # ==================================================================
    def embedding(
        self,
        file: UploadFile,
        min_quality: Optional[float] = None,
        return_crops: bool = False,
    ) -> dict:
        validate_upload_file(file)
        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        result = self.face_service.process_image(
            image,
            compute_embeddings=True,
            min_quality=min_quality,
            enforce_single=False,
        )
        timer.stop()
        self._log_pipeline("embedding", image, result["detections"], result["qualities"], timer, file)
        self._persist_log("embedding", timer, image, result["detections"], result["qualities"])

        embeddings = []
        crops = []
        for i, (det, emb) in enumerate(zip(result["detections"], result["embeddings"])):
            item = {
                "face_id": det.face_id,
                "dimension": emb.dimension,
                "model_name": emb.model_name,
                "vector": emb.vector_list,
            }
            embeddings.append(item)
            if return_crops:
                crops.append(self._b64(result["crops"][i]))

        return {
            "success": True,
            "face_count": len(embeddings),
            "embeddings": embeddings,
            "crops_base64": crops if return_crops else None,
            "model_info": self._model_info(),
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Quality
    # ==================================================================
    def quality(self, file: UploadFile) -> dict:
        validate_upload_file(file)
        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        detections = self.face_service.detect_faces(image)
        aligned = self.face_service.align_faces(image, detections)
        qualities = self.face_service.assess_quality_batch(image, detections, aligned)
        timer.stop()

        faces = [
            self._detection_dict(det, quality)
            for det, quality in zip(detections, qualities)
        ]

        if qualities:
            logger.info(
                "api.face.quality | image=%dx%d | faces=%d | best_quality=%.2f | total=%.2fms",
                image.shape[1], image.shape[0], len(faces),
                max(q.score for q in qualities), timer.elapsed_ms,
            )
        self._persist_log("quality", timer, image, detections, qualities)

        return {
            "success": True,
            "face_count": len(faces),
            "faces": faces,
            "model_info": self._model_info(),
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Extract / save faces
    # ==================================================================
    def extract(self, file: UploadFile, save_to_disk: bool = True) -> dict:
        validate_upload_file(file)
        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        result = self.face_service.process_image(
            image, compute_embeddings=True, enforce_single=False
        )
        saved_paths: List[str] = []
        faces = []
        for i, (det, quality, emb) in enumerate(
            zip(result["detections"], result["qualities"], result["embeddings"])
        ):
            path = None
            if save_to_disk:
                path, _ = self.face_service.save_face(image, det)
                saved_paths.append(path)
            faces.append({
                "face_id": det.face_id,
                "box": det.box.to_dict(),
                "confidence": round(det.confidence, 4),
                "landmarks": det.landmarks.to_list(),
                "quality": quality.to_dict(),
                "embedding": emb.to_dict(),
                "crop_base64": self._b64(result["crops"][i]),
            })
        timer.stop()
        self._log_pipeline("extract", image, result["detections"], result["qualities"], timer, file)
        self._persist_log("extract", timer, image, result["detections"], result["qualities"])

        return {
            "success": True,
            "face_count": len(faces),
            "faces": faces,
            "saved_paths": saved_paths,
            "model_info": self._model_info(),
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Preprocessing
    # ==================================================================
    def preprocess(
        self,
        file: UploadFile,
        resize_max: Optional[int],
        equalize: bool,
        color_correct: bool,
        denoise: bool,
        gamma: Optional[float],
        normalize: bool,
    ) -> dict:
        """Apply the reusable preprocessing pipeline and return the result."""
        from backend.ai.face_engine.preprocessing.preprocessor import ImagePreprocessor

        validate_upload_file(file)
        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        preprocessor = ImagePreprocessor()
        processed = preprocessor.apply(
            image,
            resize_max=resize_max,
            equalize=equalize,
            color_correct=color_correct,
            denoise=denoise,
            gamma=gamma,
            normalize=normalize,
        )
        timer.stop()

        params = {
            "resize_max": resize_max,
            "equalize": equalize,
            "color_correct": color_correct,
            "denoise": denoise,
            "gamma": gamma,
            "normalize": normalize,
        }
        logger.info(
            "api.face.preprocess | image=%dx%d -> %dx%d | dtype=%s | params=%s | total=%.2fms",
            image.shape[1], image.shape[0],
            processed.shape[1], processed.shape[0],
            processed.dtype, params, timer.elapsed_ms,
        )
        self._persist_log("preprocess", timer, image)

        return {
            "success": True,
            "input_size": {"width": image.shape[1], "height": image.shape[0]},
            "output_size": {"width": processed.shape[1], "height": processed.shape[0]},
            "dtype": str(processed.dtype),
            "params": params,
            "image_base64": self._b64(processed),
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Compare
    # ==================================================================
    def compare(
        self,
        file_a: Optional[UploadFile],
        file_b: Optional[UploadFile],
        embedding_a: Optional[List[float]],
        embedding_b: Optional[List[float]],
        metric: str,
        threshold: Optional[float],
    ) -> dict:
        timer = Timer().start()
        emb_a, model_a = self._resolve_embedding(file_a, embedding_a, "A")
        emb_b, model_b = self._resolve_embedding(file_b, embedding_b, "B")

        result: ComparisonResult = self.face_service.compare_faces(
            emb_a, emb_b, metric=metric, threshold=threshold
        )
        timer.stop()

        logger.info(
            "api.face.compare | metric=%s | score=%.4f | threshold=%.4f | match=%s | total=%.2fms",
            result.metric, result.similarity_score, result.threshold,
            result.is_match, timer.elapsed_ms,
        )
        self._persist_log("compare", timer)
        return {
            "success": True,
            "metric": result.metric,
            "threshold": result.threshold,
            "similarity_score": result.similarity_score,
            "distance": result.distance,
            "confidence": result.confidence,
            "is_match": result.is_match,
            "embedding_a_model": model_a,
            "embedding_b_model": model_b,
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    def _resolve_embedding(
        self,
        file: Optional[UploadFile],
        vector: Optional[List[float]],
        label: str,
    ) -> Tuple[np.ndarray, Optional[str]]:
        if vector is not None:
            if not vector:
                raise ValidationError(f"embedding_{label.lower()} must not be empty")
            arr = np.asarray(vector, dtype=np.float64)
            if arr.ndim != 1 or arr.shape[0] != settings.AI_EMBEDDING_DIM:
                raise ValidationError(
                    f"embedding_{label.lower()} must be 1-D of length {settings.AI_EMBEDDING_DIM}"
                )
            return arr, None
        if file is None:
            raise ValidationError(
                f"Provide either embedding_{label.lower()} or image file {label}"
            )
        validate_upload_file(file)
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)
        detection = self.face_service.detect_single_face(image, enforce_single=True)
        aligned = self.face_service.align_face(image, detection)
        embedding = self.face_service.generate_embedding(aligned.image)
        return embedding.vector, embedding.model_name

    # ==================================================================
    # Indexing (enrollment)
    # ==================================================================
    def index_embedding(
        self,
        file: UploadFile,
        criminal_id: int,
        image_id: Optional[int],
        min_quality: Optional[float],
        check_duplicates: bool,
        return_embedding: bool,
    ) -> dict:
        validate_upload_file(file)
        self.embedding_repo.assert_criminal_exists(criminal_id)

        timer = Timer().start()
        data = file.file.read()
        image = self.face_service.decode_image(data, content_type=file.content_type)

        # Single-person enrollment
        result = self.face_service.process_image(
            image,
            compute_embeddings=True,
            min_quality=min_quality,
            enforce_single=True,
        )
        det = result["detections"][0]
        embedding: FaceEmbedding = result["embeddings"][0]
        quality: FaceQuality = result["qualities"][0]

        # Duplicate check against existing enrollments
        is_duplicate = False
        if check_duplicates:
            existing = self.embedding_repo.get_all_vectors()
            flags = self.face_service.check_duplicate([embedding], existing)
            is_duplicate = flags[0]
            if is_duplicate:
                logger.warning(
                    "face.index duplicate rejected | criminal=%d | embedding dim=%d",
                    criminal_id, embedding.dimension,
                )

        quality_metadata = {
            **quality.to_dict(),
            "image_id": image_id,
            "detector_model": self.face_service.detector.model_name,
            "is_duplicate": is_duplicate,
        }

        record = self.embedding_repo.create_embedding(
            criminal_id=criminal_id,
            embedding=embedding,
            image_id=image_id,
            quality_metadata=quality_metadata,
        )

        # Sync in-memory index (already loaded index picks up the new row
        # during a cold-start rebuild, so guard against double-insert)
        index = self._ensure_index_loaded()
        if index.get_entry(record.id) is None:
            index.insert(
                FaceIndexEntry(
                    id=record.id,
                    criminal_id=criminal_id,
                    image_id=image_id,
                    vector=embedding.vector,
                    model_name=embedding.model_name,
                    metadata=self.embedding_repo._metadata_payload(record),
                )
            )
        timer.stop()

        logger.info(
            "api.face.index | id=%d | criminal=%d | quality=%.2f | duplicate=%s | model=%s | total=%.2fms",
            record.id, criminal_id, quality.score, is_duplicate,
            embedding.model_name, timer.elapsed_ms,
        )
        self._persist_log(
            "index", timer, image, [det], [quality],
            criminal_id=criminal_id, image_id=image_id,
        )

        response = {
            "success": True,
            "id": record.id,
            "criminal_id": record.criminal_id,
            "image_id": record.image_id,
            "model_name": record.model_name,
            "created_at": record.created_at,
            "quality": quality.to_dict(),
            "is_duplicate": is_duplicate,
        }
        if return_embedding:
            response["embedding"] = embedding.to_dict()
        return response

    # ==================================================================
    # Index management
    # ==================================================================
    def get_index_record(self, embedding_id: int) -> dict:
        record = self.embedding_repo.get_embedding(embedding_id)
        if not record:
            raise EmbeddingNotFoundError(f"Embedding record {embedding_id} not found")
        return {
            "success": True,
            "id": record.id,
            "criminal_id": record.criminal_id,
            "image_id": record.image_id,
            "model_name": record.model_name,
            "created_at": record.created_at,
            "metadata": self.embedding_repo._metadata_payload(record),
        }

    def delete_index_record(self, embedding_id: int) -> dict:
        removed = self.embedding_repo.delete_embedding(embedding_id)
        if not removed:
            raise EmbeddingNotFoundError(f"Embedding record {embedding_id} not found")
        self._index.delete(embedding_id)
        return {"success": True, "message": f"Embedding record {embedding_id} deleted"}

    def list_index_records(self, criminal_id: Optional[int], page: int, size: int) -> dict:
        if criminal_id:
            rows = self.embedding_repo.get_by_criminal(criminal_id)
        else:
            rows = self.embedding_repo.get_all(skip=(page - 1) * size, limit=size)
        total = self.embedding_repo.count_all()
        return {
            "success": True,
            "total": total,
            "page": page,
            "size": size,
            "items": [
                {
                    "id": r.id,
                    "criminal_id": r.criminal_id,
                    "image_id": r.image_id,
                    "model_name": r.model_name,
                    "created_at": r.created_at,
                    "metadata": self.embedding_repo._metadata_payload(r),
                }
                for r in rows
            ],
        }

    # ==================================================================
    # Search
    # ==================================================================
    def search(
        self,
        file: Optional[UploadFile],
        embedding: Optional[List[float]],
        criminal_id: Optional[int],
        image_id: Optional[int],
        top_k: int,
        metric: str,
        threshold: Optional[float],
    ) -> dict:
        timer = Timer().start()
        query_type = "embedding"
        query_vec: Optional[np.ndarray] = None
        exclude_ids: List[int] = []

        if embedding is not None:
            if len(embedding) != settings.AI_EMBEDDING_DIM:
                raise ValidationError(
                    f"embedding must be 1-D of length {settings.AI_EMBEDDING_DIM}"
                )
            query_vec = np.asarray(embedding, dtype=np.float32)

        elif file is not None:
            validate_upload_file(file)
            data = file.file.read()
            image = self.face_service.decode_image(data, content_type=file.content_type)
            detections = self.face_service.detect_faces(image)
            if not detections:
                raise NoFaceFoundError("No face detected in the query image")
            det = detections[0]
            aligned = self.face_service.align_face(image, det)
            emb = self.face_service.generate_embedding(aligned.image)
            query_vec = emb.vector
            query_type = "image"

        elif criminal_id is not None:
            rows = self.embedding_repo.get_by_criminal(criminal_id)
            if not rows:
                raise EmbeddingNotFoundError(
                    f"No enrollments exist for criminal {criminal_id}"
                )
            best = max(rows, key=lambda r: (r.metadata_record.quality_score if r.metadata_record else 0))
            query_vec = np.asarray(best.vector, dtype=np.float32)
            exclude_ids = [best.id for best in rows]
            query_type = "criminal"

        else:
            raise ValidationError(
                "Provide one of: embedding (JSON vector), image file, or criminal_id"
            )

        if image_id is not None:
            exclude_ids.append(int(image_id))

        index = self._ensure_index_loaded()
        result: SearchResult = index.search(
            query_vec,
            top_k=top_k,
            metric=metric,
            threshold=threshold,
            exclude_ids=exclude_ids,
        )
        timer.stop()

        logger.info(
            "api.face.search | type=%s | metric=%s | threshold=%.4f | scanned=%d | hits=%d | total=%.2fms",
            query_type, result.metric, result.threshold,
            result.total_scanned, len(result.hits), timer.elapsed_ms,
        )
        self._persist_log(
            "search", timer, criminal_id=criminal_id if criminal_id else None,
            image_id=image_id,
        )

        return {
            "success": True,
            "query_type": query_type,
            "metric": result.metric,
            "threshold": result.threshold,
            "total_scanned": result.total_scanned,
            "hits": [h.to_dict() for h in result.hits],
            "timings_ms": {"total_ms": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # Helpers
    # ==================================================================
    @staticmethod
    def _detection_dict(det, quality: Optional[FaceQuality]) -> dict:
        return {
            "face_id": det.face_id,
            "box": det.box.to_dict(),
            "confidence": round(det.confidence, 4),
            "landmarks": det.landmarks.to_list(),
            "quality": quality.to_dict() if quality else None,
            "detection_model": det.detection_model,
        }

    def _model_info(self) -> dict:
        manager = ModelManager.get_instance()
        return {
            "detector": self.face_service.detector.model_name,
            "recognition": self.face_service.embedding_generator.model_name,
            "device": manager.device_name,
        }

    @staticmethod
    def _b64(image: np.ndarray) -> str:
        from backend.ai.face_engine.utils.image_utils import encode_image_bytes
        payload = encode_image_bytes(image, fmt="jpg", quality=92)
        return base64.b64encode(payload).decode("ascii")

    @staticmethod
    def _log_pipeline(
        stage: str,
        image: np.ndarray,
        detections,
        qualities: List[FaceQuality],
        timer: Timer,
        file: UploadFile,
    ) -> None:
        logger.info(
            "api.face.%s | image=%dx%d | faces=%d | model=%s | best_quality=%.2f | total=%.2fms | file=%s",
            stage,
            image.shape[1],
            image.shape[0],
            len(detections),
            ModelManager.get_instance().device_name,
            max((q.score for q in qualities), default=0.0),
            timer.elapsed_ms,
            getattr(file, "filename", "n/a"),
        )

    def _persist_log(
        self,
        endpoint: str,
        timer: Timer,
        image: Optional[np.ndarray] = None,
        detections=None,
        qualities: Optional[List[FaceQuality]] = None,
        criminal_id: Optional[int] = None,
        image_id: Optional[int] = None,
    ) -> None:
        """Best-effort audit write to the processing_logs table."""
        manager = ModelManager.get_instance()
        self.processing_log_repo.create_log(
            endpoint=endpoint,
            latency_ms=timer.elapsed_ms,
            image_size=(int(image.shape[1]), int(image.shape[0])) if image is not None else None,
            face_count=len(detections) if detections is not None else 0,
            quality_score=max((q.score for q in qualities), default=None)
            if qualities else None,
            detector_model=self.face_service.detector.model_name,
            recognition_model=self.face_service.embedding_generator.model_name,
            device=manager.device_name,
            criminal_id=criminal_id,
            image_id=image_id,
        )
