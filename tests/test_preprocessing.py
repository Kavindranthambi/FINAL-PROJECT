"""Unit tests for the image preprocessor."""
import cv2
import numpy as np
import pytest

from backend.ai.face_engine.preprocessing.preprocessor import ImagePreprocessor
from tests.conftest import make_image


class TestResize:
    def test_small_image_unchanged(self):
        img = make_image(width=300, height=200)
        out = ImagePreprocessor.resize(img, max_side=640)
        assert out.shape == img.shape

    def test_large_image_downscaled(self):
        img = make_image(width=2000, height=1000)
        out = ImagePreprocessor.resize(img, max_side=640)
        assert max(out.shape[0], out.shape[1]) <= 640
        assert out.shape == (320, 640, 3)


class TestNormalize:
    def test_uint8_to_float01(self):
        img = make_image(color=(128, 128, 128))
        out = ImagePreprocessor.normalize(img)
        assert out.dtype == np.float32
        assert out.min() >= 0.0 and out.max() <= 1.0


class TestHistogramEqualization:
    def test_output_shape_and_dtype(self):
        img = make_image()
        out = ImagePreprocessor.histogram_equalization(img)
        assert out.shape == img.shape
        assert out.dtype == np.uint8

    def test_contrast_increase(self):
        img = make_image()
        out = ImagePreprocessor.histogram_equalization(img)
        assert out.std() > 0


class TestColorCorrection:
    def test_gray_world_balance(self):
        img = make_image(color=(80, 200, 240))
        out = ImagePreprocessor.color_correction(img)
        b, g, r = [float(ch.mean()) for ch in cv2.split(out.astype(np.float32))]
        assert max(b, g, r) - min(b, g, r) < 25


class TestNoiseReduction:
    def test_shapes_preserved(self):
        img = make_image()
        out = ImagePreprocessor.noise_reduction(img)
        assert out.shape == img.shape
        assert out.dtype == np.uint8


class TestGammaCorrection:
    def test_gamma_one_is_noop(self):
        img = make_image(color=(100, 100, 100))
        out = ImagePreprocessor.gamma_correction(img, gamma=1.0)
        assert np.array_equal(out, img)

    def test_gamma_below_one_brightens(self):
        img = make_image(color=(60, 60, 60))
        out = ImagePreprocessor.gamma_correction(img, gamma=0.5)
        assert out.mean() > img.mean()

    def test_gamma_above_one_darkens(self):
        img = make_image(color=(200, 200, 200))
        out = ImagePreprocessor.gamma_correction(img, gamma=2.5)
        assert out.mean() < img.mean()

    def test_invalid_gamma_rejected(self):
        img = make_image()
        with pytest.raises(ValueError):
            ImagePreprocessor.gamma_correction(img, gamma=9.0)

    def test_gamma_in_pipeline(self):
        img = make_image(width=300, height=200, color=(80, 80, 80))
        out = ImagePreprocessor().apply(img, gamma=0.7)
        assert out.dtype == np.uint8
        assert out.mean() > img.mean()


class TestApplyPipeline:
    def test_combined_apply(self):
        img = make_image(width=900, height=500)
        out = ImagePreprocessor().apply(
            img,
            resize_max=640,
            equalize=True,
            color_correct=True,
            denoise=True,
            normalize=True,
        )
        assert out.max() <= 1.0
        assert out.shape[1] <= 640

    def test_apply_gamma_before_normalize(self):
        img = make_image(color=(100, 100, 100))
        out = ImagePreprocessor().apply(img, gamma=0.8, normalize=True)
        assert out.dtype == np.float32
        assert out.max() <= 1.0