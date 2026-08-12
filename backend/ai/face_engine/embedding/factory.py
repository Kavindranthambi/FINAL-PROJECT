"""
Embedding generator factory - selects backend from environment.
"""
from __future__ import annotations

from backend.ai.face_engine.embedding.generator import EmbeddingGenerator
from backend.ai.face_engine.embedding.insightface_generator import InsightFaceEmbeddingGenerator
from backend.ai.face_engine.models.model_manager import ModelManager


def create_embedding_generator(model_manager: ModelManager = None) -> EmbeddingGenerator:
    """Create the configured embedding generator."""
    model_manager = model_manager or ModelManager.get_instance()
    return InsightFaceEmbeddingGenerator(model_manager)
