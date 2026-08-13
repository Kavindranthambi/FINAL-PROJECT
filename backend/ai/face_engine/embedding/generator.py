"""
Abstract face embedding generator contract.

Implementations turn an aligned face crop into a normalized embedding
vector (ArcFace = 512 dimensions). Consumers depend only on this
interface (Dependency Inversion Principle).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

import numpy as np

from backend.ai.face_engine.models.schemas import FaceEmbedding


class EmbeddingGenerator(ABC):
    """Strategy interface implemented by concrete embedding backends."""

    @abstractmethod
    def generate(self, aligned_face: np.ndarray) -> FaceEmbedding:
        """
        Generate an embedding for a single aligned face crop.

        Args:
            aligned_face: HxWx3 uint8 aligned crop (e.g. 112x112).

        Returns:
            :class:`FaceEmbedding` with an L2-normalized vector.
        """

    @abstractmethod
    def generate_batch(self, aligned_faces: List[np.ndarray]) -> List[FaceEmbedding]:
        """Generate embeddings for multiple aligned crops."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Identifier of the recognition model (e.g. arcface-w600k-r50)."""
