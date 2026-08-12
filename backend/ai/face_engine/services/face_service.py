"""
FaceService - the reusable, framework-agnostic facade of the AI Face
Processing Engine.

Every consumer (Historical CCTV, Live Camera, Witness AI, Mobile App,
Criminal Database) must use this service instead of touching detector /
aligner / embedding internals directly.

Responsibilities
----------------
* decode images                     (bytes -> numpy)
* detect faces                      (single / multiple / small / rotated / low-res)
* align faces                       (rotation / tilt / perspective correction)
* assess quality                    (blur / brightness / pose / occlusion / dupes)
* extract & persist face crops      (save / load)
* generate embeddings               (single + batch)
* compare faces                     (cosine / euclidean + configurable threshold)
* full pipeline orchestration       (image -> faces + embeddings + crops)
"""
from __future__ import annotations

import os
import uuid
from typing import List, Optional, Tuple

import numpy as np

from backend.ai.face_engine.alignment.aligner import FaceAligner
from backend.ai.face_engine.alignment.factory import create_aligner
from backend.ai.face_engine.detection.detector import FaceDetector
from backend.ai.face_engine.detection.factory import create_detector
from backend.ai.face_engine.embedding.generator import EmbeddingGenerator
from backend.ai.face_engine.embedding.factory import create_embedding_generator
from backend.ai.face_engine.models.model_manager import ModelManager
from backend.ai.face_engine.models.schemas import (
    AlignedFace,
    ComparisonResult,
    FaceDetection,
    FaceEmbedding,
    FaceQuality,
)
from backend.ai.face_engine.quality.assessor import FaceQualityAssessor
from backend.ai.face_engine.similarity.engine import SimilarityEngine
from backend.ai.face_engine.utils.image_utils import (
    crop_to_box,
    decode_image_bytes,
    encode_image_bytes,
    save_image_bytes,
)
from backend.ai.face_engine.utils.timing import Timer
from backend.config.config import settings
from backend.utils.exceptions import (
    InvalidImageError,
    LowQualityImageError,
    MultipleFacesError,
    NoFaceFoundError,
)
from backend.utils.logger import logger


class FaceService:
    """Facade over the detection / alignment / quality / embedding stack."""

    def __init__(
        self,
        detector: Optional[FaceDetector] = None,
        aligner: Optional[FaceAligner] = None,
        embedding_generator: Optional[EmbeddingGenerator] = None,
        quality_assessor: Optional[FaceQualityAssessor] = None,
        similarity_engine: Optional[SimilarityEngine] = None,
        model_manager: Optional[ModelManager] = None,
    ) -> None:
        manager = model_manager or ModelManager.get_instance()
        self.detector = detector or create_detector(manager)
        self.aligner = aligner or create_aligner()
        self.embedding_generator = embedding_generator or create_embedding_generator(manager)
        self.quality_assessor = quality_assessor or FaceQualityAssessor()
        self.similarity_engine = similarity_engine or SimilarityEngine()

    # ==================================================================
    # 1. Decoding
    # ==================================================================
    @staticmethod
    def decode_image(data: bytes, content_type: Optional[str] = None) -> np.ndarray:
        """Decode raw bytes into a BGR numpy image (validates format/size)."""
        return decode_image_bytes(data, content_type)

    @staticmethod
    def encode_image(image: np.ndarray, fmt: str = "jpg", quality: int = 95) -> bytes:
        """Encode a BGR image back to bytes for API responses."""
        return encode_image_bytes(image, fmt=fmt, quality=quality)

    # ==================================================================
    # 2. Detection
    # ==================================================================
    def detect_faces(
        self,
        image: np.ndarray,
        min_confidence: Optional[float] = None,
    ) -> List[FaceDetection]:
        """Detect all faces. Returns detections sorted by confidence desc."""
        if image is None:
            raise InvalidImageError("Image must not be None")

        timer = Timer().start()
        detections = self.detector.detect(image)
        timer.stop()

        min_conf = min_confidence if min_confidence is not None else settings.AI_DET_THRESHOLD
        detections = [d for d in detections if d.confidence >= min_conf]

        # Contract: results are always sorted by confidence (highest first),
        # regardless of the detection backend implementation.
        detections.sort(key=lambda d: d.confidence, reverse=True)

        logger.info(
            "face.detect | faces=%d | image=%dx%d | model=%s | inference=%.2fms",
            len(detections),
            image.shape[1],
            image.shape[0],
            self.detector.model_name,
            timer.elapsed_ms,
        )
        return detections

    def detect_single_face(
        self,
        image: np.ndarray,
        enforce_single: bool = True,
        min_confidence: Optional[float] = None,
    ) -> FaceDetection:
        """
        Convenience for enrollment-style flows:
        - No faces    -> NoFaceFoundError
        - Many faces  -> MultipleFacesError when *enforce_single* is True,
                         otherwise the largest/highest-confidence face.
        """
        detections = self.detect_faces(image, min_confidence=min_confidence)
        if not detections:
            raise NoFaceFoundError("No face detected in the provided image")
        if len(detections) > 1 and enforce_single:
            raise MultipleFacesError(
                f"{len(detections)} faces detected; exactly one face is required. "
                "Pass a single-person photo or set enforce_single=False."
            )
        return detections[0]

    # ==================================================================
    # 3. Alignment
    # ==================================================================
    def align_face(self, image: np.ndarray, detection: FaceDetection) -> AlignedFace:
        """Align one face: corrects rotation, tilt and perspective."""
        return self.aligner.align(image, detection)

    def align_faces(self, image: np.ndarray, detections: List[FaceDetection]) -> List[AlignedFace]:
        """Align every detection in the image (batch)."""
        timer = Timer().start()
        aligned = [self.aligner.align(image, det) for det in detections]
        timer.stop()
        logger.debug("face.align | faces=%d | size=%d | elapsed=%.2fms",
                     len(aligned), settings.AI_ALIGN_SIZE, timer.elapsed_ms)
        return aligned

    # ==================================================================
    # 4. Quality
    # ==================================================================
    def assess_quality(
        self,
        image: np.ndarray,
        detection: FaceDetection,
        aligned: Optional[np.ndarray] = None,
    ) -> FaceQuality:
        """Full quality assessment for a single face."""
        return self.quality_assessor.assess(image, detection, aligned)

    def assess_quality_batch(
        self,
        image: np.ndarray,
        detections: List[FaceDetection],
        aligned_faces: Optional[List[AlignedFace]] = None,
    ) -> List[FaceQuality]:
        """Quality assessment for all detected faces."""
        aligned_imgs = (
            [f.image for f in aligned_faces] if aligned_faces else None
        )
        transforms = (
            [f.transform_matrix for f in aligned_faces] if aligned_faces else None
        )
        return self.quality_assessor.assess_batch(
            image, detections, aligned_imgs, transforms
        )

    # ==================================================================
    # 5. Cropping / persistence
    # ==================================================================
    @staticmethod
    def crop_face(
        image: np.ndarray, detection: FaceDetection, margin_ratio: float = 0.15
    ) -> np.ndarray:
        """Extract the tight face crop from the source image."""
        return crop_to_box(image, detection.box, margin_ratio=margin_ratio)

    def extract_faces(
        self,
        image: np.ndarray,
        detections: List[FaceDetection],
        margin_ratio: float = 0.15,
    ) -> List[np.ndarray]:
        """Crop every detected face from the image."""
        return [self.crop_face(image, d, margin_ratio=margin_ratio) for d in detections]

    def save_face(
        self,
        image: np.ndarray,
        detection: Optional[FaceDetection] = None,
        output_dir: Optional[str] = None,
        fmt: str = "jpg",
        quality: int = 95,
        filename: Optional[str] = None,
    ) -> Tuple[str, bytes]:
        """
        Persist a face crop to disk.

        Returns:
            (absolute_path, encoded_bytes) of the saved crop.
        """
        output_dir = output_dir or settings.AI_FACE_OUTPUT_DIR
        crop = self.crop_face(image, detection) if detection else image
        filename = filename or f"face_{uuid.uuid4().hex}.{fmt}"
        if not filename.lower().endswith(f".{fmt}"):
            filename = f"{filename}.{fmt}"
        path = save_image_bytes(crop, output_dir, filename, fmt=fmt, quality=quality)
        logger.info("face.save | path=%s | size=%s", path, crop.shape)
        return path, encode_image_bytes(crop, fmt=fmt, quality=quality)

    def load_face(self, path: str) -> np.ndarray:
        """Load a previously saved face crop from disk."""
        from backend.ai.face_engine.utils.image_utils import load_image_from_disk
        return load_image_from_disk(path)

    # ==================================================================
    # 6. Embeddings
    # ==================================================================
    def generate_embedding(self, aligned_face: np.ndarray) -> FaceEmbedding:
        """Generate a 512-d ArcFace embedding from an aligned crop."""
        timer = Timer().start()
        embedding = self.embedding_generator.generate(aligned_face)
        timer.stop()
        logger.info(
            "face.embedding | model=%s | dim=%d | inference=%.2fms",
            embedding.model_name,
            embedding.dimension,
            timer.elapsed_ms,
        )
        return embedding

    def generate_embeddings(self, aligned_faces: List[np.ndarray]) -> List[FaceEmbedding]:
        """Batch embedding generation."""
        timer = Timer().start()
        embeddings = self.embedding_generator.generate_batch(aligned_faces)
        timer.stop()
        logger.info(
            "face.embedding.batch | count=%d | model=%s | inference=%.2fms",
            len(embeddings),
            self.embedding_generator.model_name,
            timer.elapsed_ms,
        )
        return embeddings

    # ==================================================================
    # 7. Comparison
    # ==================================================================
    def compare_faces(
        self,
        embedding_a: np.ndarray,
        embedding_b: np.ndarray,
        metric: str = "cosine",
        threshold: Optional[float] = None,
    ) -> ComparisonResult:
        """Compare two embeddings with a configurable metric and threshold."""
        result = self.similarity_engine.compare(embedding_a, embedding_b, metric, threshold)
        logger.info(
            "face.compare | metric=%s | score=%.4f | threshold=%.4f | match=%s",
            result.metric, result.similarity_score, result.threshold, result.is_match,
        )
        return result

    # ==================================================================
    # 8. Full pipeline
    # ==================================================================
    def process_image(
        self,
        image: np.ndarray,
        compute_embeddings: bool = True,
        min_quality: Optional[float] = None,
        enforce_single: bool = False,
    ) -> dict:
        """
        End-to-end processing:
        detect -> align -> quality -> (optional) embeddings + crops.

        Returns a dict with keys: detections, qualities, embeddings,
        aligned_faces, crops, model_info, timings.
        """
        min_quality = min_quality if min_quality is not None else settings.AI_MIN_QUALITY_SCORE
        timer = Timer().start()

        detections = self.detect_faces(image)
        if not detections:
            raise NoFaceFoundError("No face detected in the provided image")
        if enforce_single and len(detections) > 1:
            raise MultipleFacesError(
                f"{len(detections)} faces detected; exactly one face is required"
            )

        aligned_faces = self.align_faces(image, detections)
        qualities = self.assess_quality_batch(image, detections, aligned_faces)

        # Apply the quality gate (reject blurry / tiny / low-light faces)
        kept: List[int] = []
        for i, quality in enumerate(qualities):
            if quality.score < min_quality:
                logger.warning(
                    "face.rejected | face_id=%d | quality=%.2f < min=%.2f | flags=%s",
                    detections[i].face_id, quality.score, min_quality,
                    {
                        "blurred": quality.is_blurred,
                        "tiny": quality.is_tiny,
                        "low_light": quality.is_low_light,
                        "occluded": quality.is_occluded,
                    },
                )
                continue
            kept.append(i)

        if not kept:
            raise LowQualityImageError(
                f"All detected faces failed the minimum quality gate ({min_quality:.1f})"
            )

        detections = [detections[i] for i in kept]
        aligned_faces = [aligned_faces[i] for i in kept]
        qualities = [qualities[i] for i in kept]
        crops = self.extract_faces(image, detections)

        embeddings: List[FaceEmbedding] = []
        if compute_embeddings:
            embeddings = self.generate_embeddings([f.image for f in aligned_faces])

        timer.stop()
        logger.info(
            "face.pipeline | input=%dx%d | kept=%d | embeddings=%d | quality_min=%.2f | total=%.2fms",
            image.shape[1], image.shape[0], len(detections), len(embeddings),
            min_quality, timer.elapsed_ms,
        )

        return {
            "detections": detections,
            "qualities": qualities,
            "aligned_faces": aligned_faces,
            "embeddings": embeddings,
            "crops": crops,
            "model_info": {
                "detector": self.detector.model_name,
                "recognition": self.embedding_generator.model_name,
                "device": ModelManager.get_instance().device_name,
            },
            "timings_ms": {"total": round(timer.elapsed_ms, 2)},
        }

    # ==================================================================
    # 9. Duplicate detection
    # ==================================================================
    @staticmethod
    def check_duplicate(
        embeddings: List[FaceEmbedding],
        existing_vectors: List[np.ndarray],
        threshold: Optional[float] = None,
    ) -> List[bool]:
        """
        Flag embeddings that already match an existing enrollment vector.

        Returns a boolean list aligned with *embeddings*.
        """
        if not existing_vectors:
            return [False] * len(embeddings)

        engine = SimilarityEngine()
        flags: List[bool] = []
        for embedding in embeddings:
            is_duplicate = False
            for existing in existing_vectors:
                result = engine.compare(
                    embedding.vector,
                    existing,
                    metric=settings.AI_DEFAULT_METRIC,
                    threshold=threshold,
                )
                if result.is_match:
                    is_duplicate = True
                    break
            flags.append(is_duplicate)
        return flags
