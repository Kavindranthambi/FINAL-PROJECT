"""Geometry helpers: IoU, NMS, aspect-ratio utilities."""
from __future__ import annotations

from typing import List, Sequence

import numpy as np

from backend.ai.face_engine.models.schemas import FaceBox


def iou(a: FaceBox, b: FaceBox) -> float:
    """Intersection-over-union of two boxes in [0, 1]."""
    x1 = max(a.x, b.x)
    y1 = max(a.y, b.y)
    x2 = min(a.x + a.width, b.x + b.width)
    y2 = min(a.y + a.height, b.y + b.height)
    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter = inter_w * inter_h
    union = a.area + b.area - inter
    if union <= 0:
        return 0.0
    return inter / union


def nms_boxes(boxes: Sequence[FaceBox], scores: Sequence[float], iou_threshold: float = 0.5) -> List[int]:
    """
    Greedy non-maximum suppression.

    Args:
        boxes: list of detected boxes.
        scores: list of matching confidence scores.
        iou_threshold: boxes with IoU above this and lower score are suppressed.

    Returns:
        Indices of the surviving boxes.
    """
    if not boxes:
        return []
    order = sorted(range(len(boxes)), key=lambda i: scores[i], reverse=True)
    keep: List[int] = []
    while order:
        idx = order.pop(0)
        keep.append(idx)
        order = [
            j for j in order if iou(boxes[idx], boxes[j]) <= iou_threshold
        ]
    return keep


def bbox_center_to_xyxy(
    center_x: float, center_y: float, width: float, height: float
) -> tuple:
    """Convert center-width-height to x1y1x2y2."""
    return (
        center_x - width / 2.0,
        center_y - height / 2.0,
        center_x + width / 2.0,
        center_y + height / 2.0,
    )


def clip_box_to_image(box: FaceBox, width: int, height: int) -> FaceBox:
    """Clamp a box to image bounds."""
    x1 = max(0.0, box.x)
    y1 = max(0.0, box.y)
    x2 = min(float(width), box.x + box.width)
    y2 = min(float(height), box.y + box.height)
    return FaceBox(x=x1, y=y1, width=x2 - x1, height=y2 - y1)
