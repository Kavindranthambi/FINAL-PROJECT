"""Unit tests for geometry helpers (IoU, NMS)."""
import pytest

from backend.ai.face_engine.models.schemas import FaceBox
from backend.ai.face_engine.utils.geometry import iou, nms_boxes


class TestIoU:
    def test_overlapping_boxes(self):
        a = FaceBox(x=0, y=0, width=10, height=10)
        b = FaceBox(x=5, y=0, width=10, height=10)
        assert iou(a, b) == pytest.approx(1 / 3, abs=1e-4)

    def test_identical_boxes_union_is_one(self):
        a = FaceBox(x=0, y=0, width=10, height=10)
        assert iou(a, a) == 1.0

    def test_disjoint_boxes_zero(self):
        a = FaceBox(x=0, y=0, width=5, height=5)
        b = FaceBox(x=10, y=0, width=5, height=5)
        assert iou(a, b) == 0.0


class TestNMS:
    def test_nms_keeps_best_scorer(self):
        boxes = [
            FaceBox(x=0, y=0, width=10, height=10),
            FaceBox(x=1, y=1, width=10, height=10),
        ]
        keep = nms_boxes(boxes, [0.5, 0.8], iou_threshold=0.5)
        assert keep == [1]

    def test_nms_keeps_disjoint_boxes(self):
        boxes = [
            FaceBox(x=0, y=0, width=10, height=10),
            FaceBox(x=50, y=50, width=10, height=10),
        ]
        keep = nms_boxes(boxes, [0.9, 0.8])
        assert sorted(keep) == [0, 1]

    def test_nms_empty_input(self):
        assert nms_boxes([], []) == []