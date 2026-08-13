"""Domain value objects of the AI Face Processing Engine.

These dataclasses are the canonical in-engine representation of faces,
detections, quality metrics, embeddings and search results. They are
intentionally dependency-free (no numpy on the public dataclass layer)
so they can be serialized by Pydantic/JSON anywhere in the stack.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import List, Optional

import numpy as np


# ------------------------------------------------------------------
# Bounding boxes & landmarks
# ------------------------------------------------------------------
@dataclass
class FaceBox:
    """Axis-aligned bounding box in image pixel coordinates."""
    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        # Guarantee JSON-serializable Python floats (values often originate from numpy)
        self.x = float(self.x)
        self.y = float(self.y)
        self.width = float(self.width)
        self.height = float(self.height)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> "Point":
        return Point(self.x + self.width / 2.0, self.y + self.height / 2.0)

    @property
    def min_edge(self) -> float:
        return min(self.width, self.height)

    def to_list(self) -> List[float]:
        return [self.x, self.y, self.width, self.height]

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}

    def to_xyxy(self) -> List[float]:
        return [self.x, self.y, self.x + self.width, self.y + self.height]

    @classmethod
    def from_xyxy(cls, x1: float, y1: float, x2: float, y2: float) -> "FaceBox":
        return cls(x=x1, y=y1, width=x2 - x1, height=y2 - y1)


@dataclass
class Point:
    x: float
    y: float

    def __post_init__(self) -> None:
        self.x = float(self.x)
        self.y = float(self.y)

    def to_list(self) -> List[float]:
        return [self.x, self.y]


@dataclass
class FaceLandmarks:
    """Five key facial landmarks (pixel coordinates in the original image)."""
    left_eye: Point
    right_eye: Point
    nose: Point
    mouth_left: Point
    mouth_right: Point

    def to_list(self) -> List[List[float]]:
        return [
            self.left_eye.to_list(),
            self.right_eye.to_list(),
            self.nose.to_list(),
            self.mouth_left.to_list(),
            self.mouth_right.to_list(),
        ]

    def to_numpy(self) -> np.ndarray:
        return np.asarray(self.to_list(), dtype=np.float32)


@dataclass
class PoseAngles:
    """Estimated head pose in degrees. Positive yaw = looking right."""
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0

    def __post_init__(self) -> None:
        self.yaw = float(self.yaw)
        self.pitch = float(self.pitch)
        self.roll = float(self.roll)


# ------------------------------------------------------------------
# Detection & quality
# ------------------------------------------------------------------
@dataclass
class FaceDetection:
    """A single detected face produced by the detection engine."""
    face_id: int
    box: FaceBox
    confidence: float
    landmarks: FaceLandmarks
    detection_model: str
    quality: Optional["FaceQuality"] = None

    def __post_init__(self) -> None:
        self.face_id = int(self.face_id)
        self.confidence = float(self.confidence)

    @property
    def quality_score(self) -> float:
        return self.quality.score if self.quality else 0.0


@dataclass
class FaceQuality:
    """Quality assessment metrics of one face crop (0-100 scale unless noted)."""
    score: float                  # weighted overall quality 0-100
    blur_score: float             # 100 = sharp, 0 = heavily blurred
    sharpness: float              # raw variance-of-Laplacian value
    brightness: float             # mean luminance 0-255
    brightness_score: float       # 0-100
    resolution: int               # min crop dimension in px
    resolution_score: float       # 0-100
    pose: PoseAngles              # degrees
    pose_score: float             # 0-100
    detection_confidence: float   # 0-1
    detection_score: float        # 0-100
    is_occluded: bool             # heuristic occlusion flag
    is_tiny: bool                 # below MIN_FACE_EDGE resolution
    is_low_light: bool            # extreme darkness flag
    is_blurred: bool              # below blur floor
    is_duplicate: bool = False    # set by duplicate-check stage
    eyes_open_score: float = 100.0  # 0-100, 100 = both eyes clearly open
    is_eyes_closed: bool = False  # both eyes appear closed (blink/sleep)
    is_overlapping: bool = False  # overlaps another detected face > IoU gate

    def __post_init__(self) -> None:
        # Guarantee JSON-serializable Python-native scalars
        for field_name in (
            "score", "blur_score", "sharpness", "brightness", "brightness_score",
            "resolution", "resolution_score", "pose_score",
            "detection_confidence", "detection_score", "eyes_open_score",
        ):
            setattr(self, field_name, float(getattr(self, field_name)))
        self.resolution = int(self.resolution)

    def to_dict(self) -> dict:
        return asdict(self)


# ------------------------------------------------------------------
# Alignment & embedding
# ------------------------------------------------------------------
@dataclass
class AlignedFace:
    """A normalized, aligned face crop ready for embedding generation."""
    face_id: int
    image: np.ndarray             # uint8 BGR, AI_ALIGN_SIZE x AI_ALIGN_SIZE
    transform_matrix: np.ndarray  # 2x3 similarity transform used
    source_box: FaceBox

    @property
    def is_empty(self) -> bool:
        return self.image is None or self.image.size == 0


@dataclass
class FaceEmbedding:
    """A 512-dimensional ArcFace embedding plus provenance metadata."""
    vector: np.ndarray            # float32, normalized (L2)
    model_name: str
    dimension: int

    @property
    def vector_list(self) -> List[float]:
        return self.vector.tolist()

    def to_dict(self) -> dict:
        return {
            "dimension": self.dimension,
            "model_name": self.model_name,
            "vector": self.vector_list,
        }


@dataclass
class ComparisonResult:
    """Result of comparing two face embeddings."""
    similarity_score: float
    confidence: float
    metric: str
    threshold: float
    is_match: bool
    distance: float = 0.0  # raw distance: 1-score (cosine) or L2 norm (euclidean)

    def to_dict(self) -> dict:
        return asdict(self)


# ------------------------------------------------------------------
# Index & search
# ------------------------------------------------------------------
@dataclass
class FaceIndexEntry:
    """One embedding record inside the nearest-neighbour index."""
    id: int                       # PK of face_embeddings table
    criminal_id: int
    image_id: Optional[int]
    vector: np.ndarray            # float32 512-d normalized
    model_name: str
    metadata: dict = field(default_factory=dict)

    @property
    def vector_list(self) -> List[float]:
        return self.vector.tolist()


@dataclass
class SearchHit:
    """A single nearest-neighbour hit returned by the face index."""
    id: int
    criminal_id: int
    image_id: Optional[int]
    score: float
    is_match: bool
    metadata: dict = field(default_factory=dict)
    distance: float = 0.0  # raw distance: 1-score (cosine) or L2 norm (euclidean)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SearchResult:
    """Full top-K search response."""
    query_id: Optional[int]
    metric: str
    threshold: float
    total_scanned: int
    hits: List[SearchHit] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "query_id": self.query_id,
            "metric": self.metric,
            "threshold": self.threshold,
            "total_scanned": self.total_scanned,
            "hits": [h.to_dict() for h in self.hits],
        }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------
def vector_l2_norm(vector: np.ndarray) -> np.ndarray:
    """L2-normalize a 1D embedding vector in place of a copy."""
    v = np.asarray(vector, dtype=np.float32)
    norm = float(np.linalg.norm(v))
    if norm == 0.0 or not math.isfinite(norm):
        raise ValueError("Cannot normalize a zero or non-finite embedding vector")
    return v / norm
