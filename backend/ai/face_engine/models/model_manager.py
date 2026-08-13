"""
ModelManager - lazy singleton responsible for the lifecycle of all
pretrained AI models used by the face engine.

Design goals
------------
* Load models exactly once per process (thread-safe, double-checked lock).
* Prefer GPU (CUDA Execution Provider) and automatically fall back to CPU.
* Never block application startup: models load on first use.
* Expose deterministic metadata (device, provider, model pack) for logging.
"""
from __future__ import annotations

import os
import threading
from typing import List, Optional

import numpy as np
import onnxruntime

from backend.ai.face_engine.constants import FACE_MODEL_PACK_DEFAULT, FACE_MODEL_PACKS
from backend.config.config import settings
from backend.utils.exceptions import ModelLoadError
from backend.utils.logger import logger


class _Models:
    """Internal mutable model registry shared by all engine components."""

    def __init__(self) -> None:
        self.face_analysis = None     # insightface.app.FaceAnalysis
        self.providers: List[str] = []
        self.device_name: str = "cpu"


class ModelManager:
    """
    Thread-safe singleton that caches loaded models and exposes them to
    the detection / embedding engines.
    """

    _instance: Optional["ModelManager"] = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._models = _Models()
        self._load_lock = threading.RLock()

    # ------------------------------------------------------------------
    # Singleton access
    # ------------------------------------------------------------------
    @classmethod
    def get_instance(cls) -> "ModelManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ------------------------------------------------------------------
    # Runtime introspection
    # ------------------------------------------------------------------
    @property
    def model_pack(self) -> str:
        pack = settings.AI_FACE_MODEL_PACK.strip().lower()
        return pack if pack in FACE_MODEL_PACKS else FACE_MODEL_PACK_DEFAULT

    @property
    def available_providers(self) -> List[str]:
        return list(onnxruntime.get_available_providers())

    @property
    def device_name(self) -> str:
        return self._models.device_name

    @property
    def providers(self) -> List[str]:
        return list(self._models.providers)

    @property
    def is_gpu(self) -> bool:
        return self.device_name.startswith("cuda")

    # ------------------------------------------------------------------
    # Model loading
    # ------------------------------------------------------------------
    def _select_providers(self) -> List[str]:
        """Choose execution providers: CUDA when available, CPU otherwise."""
        available = self.available_providers
        preferred: List[str] = []
        if "CUDAExecutionProvider" in available:
            preferred = [
                ("CUDAExecutionProvider", {"device_id": 0}),
                "CPUExecutionProvider",
            ]
        elif "CPUExecutionProvider" in available:
            preferred = ["CPUExecutionProvider"]
        elif "OpenVINOExecutionProvider" in available:
            preferred = ["OpenVINOExecutionProvider", "CPUExecutionProvider"]
        else:
            preferred = ["CPUExecutionProvider"]
        return preferred

    def get_face_analysis(self):
        """
        Load (once) the InsightFace FaceAnalysis pipeline for the configured
        model pack. Returns the prepared app object.
        """
        with self._load_lock:
            if self._models.face_analysis is not None:
                return self._models.face_analysis

            try:
                from insightface.app import FaceAnalysis

                model_root = os.path.abspath(settings.AI_MODEL_ROOT)
                os.makedirs(model_root, exist_ok=True)

                providers = self._select_providers()
                provider_names = [p if isinstance(p, str) else p[0] for p in providers]

                app = FaceAnalysis(
                    name=self.model_pack,
                    root=model_root,
                    providers=providers,
                    allowed_modules=["detection", "recognition"],
                )
                det_size = self._parse_det_size(settings.AI_DET_SIZE)
                app.prepare(ctx_id=0, det_thresh=settings.AI_DET_THRESHOLD, det_size=det_size)

                self._models.face_analysis = app
                self._models.providers = provider_names
                self._models.device_name = (
                    "cuda:0" if "CUDAExecutionProvider" in provider_names else "cpu"
                )

                logger.info(
                    "AI models loaded | pack=%s | det_size=%s | providers=%s | device=%s",
                    self.model_pack,
                    det_size,
                    provider_names,
                    self._models.device_name,
                )
                return app

            except ModelLoadError:
                raise
            except Exception as exc:  # pragma: no cover - depends on environment
                logger.error("Failed to load InsightFace models: %s", exc, exc_info=True)
                raise ModelLoadError(
                    "Failed to initialize AI models. Check network access for the "
                    f"'{self.model_pack}' weight download or pre-seed {settings.AI_MODEL_ROOT}."
                ) from exc

    @staticmethod
    def _parse_det_size(raw: str):
        try:
            value = int(str(raw).strip())
            return (value, value)
        except (TypeError, ValueError):
            logger.warning("Invalid AI_DET_SIZE '%s', falling back to 640", raw)
            return (640, 640)

    # ------------------------------------------------------------------
    # GPU/CPU capabilities
    # ------------------------------------------------------------------
    @staticmethod
    def inference_device_report() -> dict:
        """Human + machine readable runtime report used by /face/status."""
        available = onnxruntime.get_available_providers()
        return {
            "onnxruntime_version": onnxruntime.__version__,
            "available_providers": available,
            "gpu_available": "CUDAExecutionProvider" in available,
        }

    @staticmethod
    def has_nvidia_gpu() -> bool:
        return "CUDAExecutionProvider" in onnxruntime.get_available_providers()


def get_model_manager() -> ModelManager:
    """DI-friendly accessor (mirrors get_db / get_storage_provider patterns)."""
    return ModelManager.get_instance()
