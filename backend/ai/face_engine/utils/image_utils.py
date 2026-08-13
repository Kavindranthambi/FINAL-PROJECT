"""
Image decoding / encoding / cropping helpers.

All engine components receive numpy images (BGR). These helpers are the
only place where raw bytes are converted to/from numpy arrays.
"""
from __future__ import annotations

import io
import os
from typing import Optional, Tuple

import cv2
import numpy as np

from backend.ai.face_engine.constants import (
    ALLOWED_CONTENT_TYPES,
    MAX_IMAGE_BYTES,
    MIN_IMAGE_DIMENSION,
    SUPPORTED_IMAGE_FORMATS,
)
from backend.ai.face_engine.models.schemas import FaceBox
from backend.utils.exceptions import (
    CorruptedImageError,
    InvalidImageError,
    UnsupportedFormatError,
)


def decode_image_bytes(data: bytes, content_type: Optional[str] = None) -> np.ndarray:
    """
    Decode raw image bytes into a BGR numpy array.

    Raises:
        InvalidImageError       - empty payload
        UnsupportedFormatError  - unknown/blocked content type or extension
        CorruptedImageError     - bytes exist but OpenCV cannot decode
    """
    if not data or len(data) == 0:
        raise InvalidImageError("Empty image payload received")

    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidImageError(f"Image exceeds the {MAX_IMAGE_BYTES // (1024 * 1024)} MB size limit")

    if content_type:
        mime = content_type.split(";")[0].strip().lower()
        if mime not in ALLOWED_CONTENT_TYPES:
            raise UnsupportedFormatError(
                f"Unsupported content type '{mime}'. Allowed: {', '.join(ALLOWED_CONTENT_TYPES)}"
            )

    buf = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if image is None:
        raise CorruptedImageError("Image data could not be decoded (corrupted or unsupported encoding)")

    h, w = image.shape[:2]
    if h < MIN_IMAGE_DIMENSION or w < MIN_IMAGE_DIMENSION:
        raise InvalidImageError(
            f"Image is too small ({w}x{h}); minimum dimension is {MIN_IMAGE_DIMENSION}px"
        )
    return image


def encode_image_bytes(image: np.ndarray, fmt: str = "jpg", quality: int = 95) -> bytes:
    """Encode a BGR numpy image to bytes (jpg/png/webp)."""
    ext = fmt.lower().lstrip(".")
    if ext not in SUPPORTED_IMAGE_FORMATS:
        raise UnsupportedFormatError(f"Unsupported output format '{fmt}'")

    if ext in ("jpg", "jpeg"):
        params = [cv2.IMWRITE_JPEG_QUALITY, int(quality)]
    elif ext == "png":
        params = [cv2.IMWRITE_PNG_COMPRESSION, 3]
    else:
        params = [cv2.IMWRITE_WEBP_QUALITY, int(quality)]

    ok, encoded = cv2.imencode(f".{ext}", image, params)
    if not ok:
        raise CorruptedImageError("Failed to encode image")
    return encoded.tobytes()


def crop_to_box(image: np.ndarray, box: FaceBox, margin_ratio: float = 0.10) -> np.ndarray:
    """Crop the image to *box*, optionally expanded by *margin_ratio*."""
    h, w = image.shape[:2]
    mw = box.width * margin_ratio
    mh = box.height * margin_ratio
    x1 = int(max(0, box.x - mw))
    y1 = int(max(0, box.y - mh))
    x2 = int(min(w, box.x + box.width + mw))
    y2 = int(min(h, box.y + box.height + mh))
    if x2 <= x1 or y2 <= y1:
        return np.zeros((0, 0, 3), dtype=np.uint8)
    return image[y1:y2, x1:x2]


def save_image_bytes(
    image: np.ndarray,
    directory: str,
    filename: str,
    fmt: str = "jpg",
    quality: int = 95,
) -> str:
    """Persist an image under *directory* and return the absolute path."""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, filename)
    payload = encode_image_bytes(image, fmt=fmt, quality=quality)
    with open(path, "wb") as fh:
        fh.write(payload)
    return path


def load_image_from_disk(path: str) -> np.ndarray:
    """Load an image from disk; raises CorruptedImageError on failure."""
    if not os.path.exists(path):
        raise InvalidImageError(f"Image file not found: {path}")
    with open(path, "rb") as fh:
        return decode_image_bytes(fh.read())


def format_bytes(num: float) -> str:
    """Human-readable byte count."""
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num) < 1024.0:
            return f"{num:.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} TB"
