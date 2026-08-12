"""
Image preprocessor.

Deterministic, idempotent transforms applied to source images before
they reach the detection / embedding stages:

* resize                 - safe downscale keeping aspect ratio
* normalize              - scale pixels to [0, 1]
* histogram_equalization - CLAHE (contrast-limited, color-safe)
* color_correction       - gray-world white balance
* noise_reduction        - bilateral filter (edge-preserving)
* gamma_correction       - power-law brightness/contrast adjustment
"""
from __future__ import annotations

import cv2
import numpy as np


class ImagePreprocessor:
    """Stateless preprocessing pipeline for face images."""

    # ------------------------------------------------------------------
    @staticmethod
    def resize(image: np.ndarray, max_side: int = 1280, keep_aspect: bool = True) -> np.ndarray:
        """Downscale large images to *max_side* on the longest edge."""
        if image.ndim != 3:
            raise ValueError("Resize requires an HxWx3 image")
        h, w = image.shape[:2]
        longest = max(h, w)
        if longest <= max_side:
            return image
        scale = max_side / float(longest)
        new_size = (int(round(w * scale)), int(round(h * scale)))
        return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)

    @staticmethod
    def normalize(image: np.ndarray) -> np.ndarray:
        """Scale uint8 [0,255] to float32 [0,1]."""
        if image.dtype == np.float32 or image.dtype == np.float64:
            return image.astype(np.float32)
        return image.astype(np.float32) / 255.0

    @staticmethod
    def histogram_equalization(image: np.ndarray, clip_limit: float = 2.0) -> np.ndarray:
        """
        CLAHE contrast enhancement on the L channel of LAB color space.
        Improves low-contrast / low-light faces without color shifting.
        """
        if image.dtype != np.uint8:
            image = (np.clip(image, 0, 1) * 255.0).astype(np.uint8)
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        l_channel, a_channel, b_channel = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8))
        l_eq = clahe.apply(l_channel)
        merged = cv2.merge((l_eq, a_channel, b_channel))
        return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)

    @staticmethod
    def color_correction(image: np.ndarray) -> np.ndarray:
        """Gray-world white balance on the BGR image."""
        if image.dtype != np.uint8:
            image = (np.clip(image, 0, 1) * 255.0).astype(np.uint8)
        b, g, r = cv2.split(image.astype(np.float32))
        mean_b, mean_g, mean_r = float(b.mean()), float(g.mean()), float(r.mean())
        gray_target = (mean_b + mean_g + mean_r) / 3.0
        b = np.clip(b * (gray_target / (mean_b + 1e-6)), 0, 255)
        g = np.clip(g * (gray_target / (mean_g + 1e-6)), 0, 255)
        r = np.clip(r * (gray_target / (mean_r + 1e-6)), 0, 255)
        return cv2.merge((b.astype(np.uint8), g.astype(np.uint8), r.astype(np.uint8)))

    @staticmethod
    def noise_reduction(image: np.ndarray, d: int = 5, sigma_color: float = 12.0) -> np.ndarray:
        """Edge-preserving bilateral denoising."""
        if image.dtype != np.uint8:
            image = (np.clip(image, 0, 1) * 255.0).astype(np.uint8)
        return cv2.bilateralFilter(image, d, sigma_color, sigma_color)

    @staticmethod
    def gamma_correction(image: np.ndarray, gamma: float = 1.2) -> np.ndarray:
        """
        Power-law intensity adjustment: gamma < 1 brightens shadows,
        gamma > 1 darkens highlights. Applied per-channel (LUT-based).
        """
        if not 0.1 <= gamma <= 5.0:
            raise ValueError("gamma must be in the range [0.1, 5.0]")
        if image.dtype != np.uint8:
            image = (np.clip(image, 0, 1) * 255.0).astype(np.uint8)
        if abs(gamma - 1.0) < 1e-6:
            return image.copy()
        lut = (np.arange(256, dtype=np.float32) / 255.0) ** gamma
        lut = np.clip(lut * 255.0, 0, 255).astype(np.uint8)
        return cv2.LUT(image, lut)

    # ------------------------------------------------------------------
    def apply(
        self,
        image: np.ndarray,
        resize_max: int | None = None,
        equalize: bool = False,
        color_correct: bool = False,
        denoise: bool = False,
        gamma: float | None = None,
        normalize: bool = False,
    ) -> np.ndarray:
        """Apply the configured preprocessing steps in a fixed order."""
        result = image
        if resize_max:
            result = self.resize(result, resize_max)
        if denoise:
            result = self.noise_reduction(result)
        if color_correct:
            result = self.color_correction(result)
        if equalize:
            result = self.histogram_equalization(result)
        if gamma is not None:
            result = self.gamma_correction(result, gamma)
        if normalize:
            result = self.normalize(result)
        return result
