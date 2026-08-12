"""Unit tests for image utils: decode / encode / crop / round-trips."""
import numpy as np
import pytest

from backend.ai.face_engine.models.schemas import FaceBox, Point
from backend.ai.face_engine.utils.image_utils import (
    crop_to_box,
    decode_image_bytes,
    encode_image_bytes,
)
from backend.utils.exceptions import (
    CorruptedImageError,
    InvalidImageError,
    UnsupportedFormatError,
)
from tests.conftest import make_image


def _jpeg_bytes(image: np.ndarray) -> bytes:
    return encode_image_bytes(image, fmt="jpg")


class TestDecode:
    def test_valid_jpeg_round_trip(self):
        img = make_image()
        payload = _jpeg_bytes(img)
        decoded = decode_image_bytes(payload, content_type="image/jpeg")
        assert decoded.shape == img.shape
        assert decoded.dtype == np.uint8

    def test_empty_payload_rejected(self):
        with pytest.raises(InvalidImageError):
            decode_image_bytes(b"")

    def test_oversized_rejected(self):
        with pytest.raises(InvalidImageError):
            decode_image_bytes(b"\xff\xd8\xff" + b"\x00" * (21 * 1024 * 1024))

    def test_corrupted_payload_rejected(self):
        with pytest.raises(CorruptedImageError):
            decode_image_bytes(b"not an image at all....")

    def test_unsupported_content_type_rejected(self):
        img = make_image()
        payload = _jpeg_bytes(img)
        with pytest.raises(UnsupportedFormatError):
            decode_image_bytes(payload, content_type="image/gif")

    def test_mime_with_parameters_accepted(self):
        img = make_image()
        payload = _jpeg_bytes(img)
        decoded = decode_image_bytes(payload, content_type="image/jpeg; charset=binary")
        assert decoded is not None

    def test_undersized_rejected(self):
        tiny = np.full((5, 5, 3), 120, dtype=np.uint8)
        with pytest.raises(InvalidImageError):
            decode_image_bytes(_jpeg_bytes(tiny))


class TestEncode:
    def test_unsupported_format_rejected(self):
        with pytest.raises(UnsupportedFormatError):
            encode_image_bytes(make_image(), fmt="tiff")

    def test_png_roundtrip(self):
        img = make_image()
        assert decode_image_bytes(encode_image_bytes(img, "png")).shape == img.shape


class TestCrop:
    def test_crop_inside_bounds(self):
        img = np.zeros((100, 100, 3), dtype=np.uint8)
        crop = crop_to_box(img, FaceBox(x=10, y=10, width=30, height=40), margin_ratio=0.0)
        assert crop.shape == (40, 30, 3)

    def test_crop_clamps_to_image(self):
        img = np.zeros((50, 50, 3), dtype=np.uint8)
        crop = crop_to_box(img, FaceBox(x=45, y=45, width=30, height=40), margin_ratio=0.0)
        assert crop.shape[0] == 5 and crop.shape[1] == 5

    def test_crop_empty_box_returns_empty(self):
        img = np.zeros((50, 50, 3), dtype=np.uint8)
        crop = crop_to_box(img, FaceBox(x=50, y=50, width=0, height=0))
        assert crop.size == 0