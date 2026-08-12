"""
InsightFace ArcFace embedding generator (w600k_r50, 512-d).

The recognition model is loaded from the configured model pack and run
through ONNX Runtime. Embeddings are L2-normalized so cosine similarity
reduces to a dot product.
"""
from __future__ import annotations

from typing import List

import numpy as np

from backend.ai.face_engine.embedding.generator import EmbeddingGenerator
from backend.ai.face_engine.models.model_manager import ModelManager
from backend.ai.face_engine.models.schemas import (
    FaceEmbedding,
    vector_l2_norm,
)
from backend.config.config import settings
from backend.utils.exceptions import InvalidImageError
from backend.utils.logger import logger


class InsightFaceEmbeddingGenerator(EmbeddingGenerator):
    """ArcFace w600k_r50 embedding backend."""

    def __init__(self, model_manager: ModelManager) -> None:
        self._model_manager = model_manager
        self._app = None

    # ------------------------------------------------------------------
    @property
    def model_name(self) -> str:
        return f"arcface-w600k_r50-{self._model_manager.model_pack}"

    def _get_app(self):
        if self._app is None:
            self._app = self._model_manager.get_face_analysis()
        return self._app

    # ------------------------------------------------------------------
    def generate(self, aligned_face: np.ndarray) -> FaceEmbedding:
        if aligned_face is None or aligned_face.size == 0 or aligned_face.ndim != 3:
            raise InvalidImageError("Embedding requires a non-empty aligned face crop")

        app = self._get_app()
        rec = app.models["recognition"]
        vec = rec.get_feat(aligned_face).flatten()
        if vec is None or vec.size == 0:
            raise InvalidImageError("Recognition model returned an empty embedding")

        return FaceEmbedding(
            vector=vector_l2_norm(vec),
            model_name=self.model_name,
            dimension=settings.AI_EMBEDDING_DIM,
        )

    def generate_batch(self, aligned_faces: List[np.ndarray]) -> List[FaceEmbedding]:
        embeddings = []
        for idx, face in enumerate(aligned_faces):
            try:
                embeddings.append(self.generate(face))
            except InvalidImageError as exc:
                logger.warning("Skipping batch embedding %d: %s", idx, exc)
                continue
        return embeddings
