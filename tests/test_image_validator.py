"""Unit tests for the image upload validator (Module 1 - Image Validation)."""
import io

import numpy as np
import pytest
from fastapi import UploadFile

from backend.ai.face_engine.constants import MAX_IMAGE_BYTES
from backend.utils.exceptions import (
    CorruptedImageError,
    InvalidImageError,
    UnsupportedFormatError,
)
from backend.validators.image_validator import (
    validate_image_bytes,
    validate_upload_file,
)


def make_upload(img: np.ndarray, content_type: str = "image/jpeg") -> UploadFile:
    import cv2
    from starlette.datastructures import Headers
    fmt = "jpg" if content_type == "image/jpeg" else content_type.split("/")[1]
    ok, encoded = cv2.imencode(f".{fmt}", img)
    assert ok
    return UploadFile(
        filename=f"test.{fmt}",
        file=io.BytesIO(encoded.tobytes()),
        headers=Headers({"content-type": content_type}),
    )


class TestUploadValidation:
    def test_valid_jpeg_passes(self):
        img = np.full((200, 200, 3), 128, dtype=np.uint8)
        validate_upload_file(make_upload(img))

    def test_valid_png_passes(self):
        img = np.full((200, 200, 3), 128, dtype=np.uint8)
        validate_upload_file(make_upload(img, "image/png"))

    def test_unsupported_content_type_rejected(self):
        img = np.full((200, 200, 3), 128, dtype=np.uint8)
        from starlette.datastructures import Headers
        import cv2
        ok, encoded = cv2.imencode(".jpg", img)
        assert ok
        upload = UploadFile(
            filename="test.gif",
            file=io.BytesIO(encoded.tobytes()),
            headers=Headers({"content-type": "image/gif"}),
        )
        with pytest.raises(UnsupportedFormatError):
            validate_upload_file(upload)

    def test_corrupted_payload_rejected(self):
        data = b"\xff\xd8\xff" + b"\x00" * 64
        with pytest.raises(CorruptedImageError):
            validate_image_bytes(data, content_type="image/jpeg")

    def test_oversized_payload_rejected(self):
        data = b"x" * (MAX_IMAGE_BYTES + 1)
        with pytest.raises(InvalidImageError):
            validate_image_bytes(data)

    def test_empty_payload_rejected(self):
        with pytest.raises(InvalidImageError):
            validate_image_bytes(b"")


class TestGeometryValidation:
    def test_too_small_resolution_rejected(self):
        img = np.full((32, 32, 3), 128, dtype=np.uint8)
        with pytest.raises(InvalidImageError):
            validate_upload_file(make_upload(img))

    def test_extreme_aspect_ratio_rejected(self):
        img = np.full((32, 2000, 3), 128, dtype=np.uint8)
        with pytest.raises(InvalidImageError):
            validate_upload_file(make_upload(img))

    def test_wide_but_reasonable_ratio_accepted(self):
        img = np.full((120, 1600, 3), 128, dtype=np.uint8)  # 13.3:1 < 16:1
        validate_upload_file(make_upload(img))

    def test_square_image_accepted(self):
        img = np.full((320, 320, 3), 128, dtype=np.uint8)
        validate_upload_file(make_upload(img))
