"""
FacePipeline - convenience orchestration wrapper.

While FaceService exposes granular operations, FacePipeline composes
them into high-level workflows used by downstream modules and the API
layer: detect-only, quality-gated pipeline, and full enrollment flow.
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np

from backend.ai.face_engine.models.schemas import FaceDetection, FaceEmbedding
from backend.ai.face_engine.services.face_service import FaceService
from backend.utils.logger import logger


class FacePipeline:
    """Composable high-level workflows over FaceService."""

    def __init__(self, face_service: Optional[FaceService] = None) -> None:
        self.face_service = face_service or FaceService()

    # ------------------------------------------------------------------
    def detect_only(self, image: np.ndarray) -> dict:
        """Detection + alignment + quality, no embeddings (CCTV-style bulk)."""
        result = self.face_service.process_image(
            image, compute_embeddings=False, enforce_single=False
        )
        return {
            "faces": [
                {
                    "face_id": det.face_id,
                    "box": det.box.to_list(),
                    "confidence": round(det.confidence, 4),
                    "landmarks": det.landmarks.to_list(),
                    "quality": result["qualities"][i].to_dict(),
                }
                for i, det in enumerate(result["detections"])
            ],
            "model_info": result["model_info"],
            "timings_ms": result["timings_ms"],
        }

    # ------------------------------------------------------------------
    def enroll(self, image: np.ndarray, min_quality: Optional[float] = None) -> dict:
        """Single-person enrollment: best face -> embedding + crop."""
        result = self.face_service.process_image(
            image,
            compute_embeddings=True,
            min_quality=min_quality,
            enforce_single=True,
        )
        det = result["detections"][0]
        emb = result["embeddings"][0]
        return {
            "face": {
                "face_id": det.face_id,
                "box": det.box.to_list(),
                "confidence": round(det.confidence, 4),
                "landmarks": det.landmarks.to_list(),
                "quality": result["qualities"][0].to_dict(),
            },
            "embedding": emb.to_dict(),
            "crop_base64": None,  # populated by API layer when requested
            "model_info": result["model_info"],
            "timings_ms": result["timings_ms"],
        }

    # ------------------------------------------------------------------
    def embed_multiple(self, image: np.ndarray) -> List[FaceEmbedding]:
        """Embed every face in the image (multi-face surveillance use)."""
        result = self.face_service.process_image(
            image, compute_embeddings=True, enforce_single=False
        )
        logger.info("pipeline.embed_multiple | faces=%d", len(result["embeddings"]))
        return result["embeddings"]
