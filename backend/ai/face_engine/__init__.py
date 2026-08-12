"""
THIRD EYE - Reusable AI Face Processing Engine (Sprint 3)
==========================================================

A framework-agnostic, production-grade face processing engine built on
InsightFace (ArcFace / RetinaFace) and ONNX Runtime.

Every downstream module (Historical CCTV, Live Camera, Witness AI,
Mobile App) MUST consume this engine instead of implementing face
recognition themselves.

Architecture
------------
+------------------------------------------------------------------+
|                    FacePipeline / FaceService                     |   Orchestration
+------------------------------------------------------------------+
|  Detection  ->  Alignment  ->  Quality  ->  Embedding  -> Index  |   Domain modules
+------------------------------------------------------------------+
|                    ModelManager (lazy, GPU/CPU)                  |   Model lifecycle
+------------------------------------------------------------------+
|        InsightFace (ArcFace w600k_r50 + RetinaFace buffalo_l)    |   Pretrained weights
+------------------------------------------------------------------+
|                 ONNX Runtime (CUDA -> CPU fallback)              |   Inference runtime
+------------------------------------------------------------------+
"""

from backend.ai.face_engine.constants import (
    SIMILARITY_METRIC_COSINE,
    SIMILARITY_METRIC_EUCLIDEAN,
    FACE_MODEL_PACKS,
)

__all__ = [
    "SIMILARITY_METRIC_COSINE",
    "SIMILARITY_METRIC_EUCLIDEAN",
    "FACE_MODEL_PACKS",
]
