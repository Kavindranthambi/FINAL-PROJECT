"""
Image validators - defense-in-depth before the AI engine runs.

Validates content type, magic bytes, payload size, decodability,
resolution and aspect ratio so the AI pipeline never receives
garbage input.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
from fastapi import UploadFile

from backend.ai.face_engine.constants import (
    ALLOWED_CONTENT_TYPES,
    MAX_IMAGE_ASPECT_RATIO,
    MAX_IMAGE_BYTES,
    MIN_IMAGE_RESOLUTION,
)
from backend.ai.face_engine.utils.image_utils import decode_image_bytes
from backend.utils.exceptions import (
    CorruptedImageError,
    InvalidImageError,
    UnsupportedFormatError,
)


# Magic byte signatures (first bytes of the file)
_MAGIC_SIGNATURES = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),  # confirmed below via WEBP tag
    "image/bmp": (b"BM",),
}


def validate_upload_file(file: UploadFile) -> None:
    """Validate a multipart upload before any AI processing."""
    if file is None:
        raise InvalidImageError("No image file provided")

    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise UnsupportedFormatError(
            f"Unsupported file format '{content_type or 'unknown'}'. "
            f"Allowed: {', '.join(ALLOWED_CONTENT_TYPES)}"
        )

    data = _read_limited(file)
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidImageError(f"Image exceeds the {MAX_IMAGE_BYTES // (1024 * 1024)} MB limit")

    _validate_magic_bytes(data, content_type)

    # Full decode (catches corruption early and warms the cache)
    image = decode_image_bytes(data, content_type=content_type)
    if image is None:
        raise CorruptedImageError("Image could not be decoded")

    _validate_geometry(image)

    # Rewind so downstream consumers can read the stream again
    file.file.seek(0)


def _read_limited(file: UploadFile, limit: int = MAX_IMAGE_BYTES + 1024) -> bytes:
    """Read upload bytes with a size guard."""
    try:
        data = file.file.read(limit + 1)
    except Exception as exc:
        raise CorruptedImageError(f"Failed reading upload stream: {exc}") from exc
    if len(data) > limit:
        raise InvalidImageError(f"Image exceeds the {limit // (1024 * 1024)} MB limit")
    return data


def _validate_magic_bytes(data: bytes, content_type: str) -> None:
    """Verify the declared content type matches the actual file signature."""
    signatures = _MAGIC_SIGNATURES.get(content_type)
    if not signatures:
        return
    for sig in signatures:
        if data[: len(sig)] == sig:
            if content_type == "image/webp":
                # RIFF header must contain the WEBP tag at offset 8
                if data[8:12] != b"WEBP":
                    break
            return
    raise UnsupportedFormatError(
        f"File content does not match declared type '{content_type}'"
    )


def validate_image_bytes(data: bytes, content_type: Optional[str] = None) -> None:
    """Validate raw byte payloads (e.g. base64-decoded input)."""
    if not data:
        raise InvalidImageError("Empty image payload")
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidImageError(f"Image exceeds the {MAX_IMAGE_BYTES // (1024 * 1024)} MB limit")
    image = decode_image_bytes(data, content_type=content_type)
    if image is None:
        raise CorruptedImageError("Image could not be decoded")
    _validate_geometry(image)


def _validate_geometry(image: np.ndarray) -> None:
    """Validate resolution and aspect ratio of a decoded image."""
    if image.ndim != 3 or image.shape[0] < 1 or image.shape[1] < 1:
        raise InvalidImageError("Image has an invalid shape")
    h, w = image.shape[:2]
    if min(h, w) < MIN_IMAGE_RESOLUTION:
        raise InvalidImageError(
            f"Image resolution too low ({w}x{h}); minimum edge is {MIN_IMAGE_RESOLUTION}px"
        )
    aspect = max(h, w) / float(max(min(h, w), 1))
    if aspect > MAX_IMAGE_ASPECT_RATIO:
        raise InvalidImageError(
            f"Image aspect ratio {aspect:.1f}:1 exceeds the allowed "
            f"{MAX_IMAGE_ASPECT_RATIO:.0f}:1 limit"
        )
