"""Central constants for the AI Face Processing Engine."""

# ---------------------------------------------------------------
# Model packs shipped by InsightFace (pretrained weights)
# - buffalo_l : RetinaFace detection + ArcFace w600k_r50 recognition (recommended)
# - buffalo_s / buffalo_m : lighter variants
# - buffalo_sc : sketch/child models (heavier)
# ---------------------------------------------------------------
FACE_MODEL_PACKS = ["buffalo_s", "buffalo_m", "buffalo_l", "buffalo_sc"]

FACE_MODEL_PACK_DEFAULT = "buffalo_l"

# InsightFace module names used inside a model pack
MODULE_DETECTION = "detection"
MODULE_RECOGNITION = "recognition"

# ArcFace output embedding dimension
EMBEDDING_DIM_DEFAULT = 512

# ---------------------------------------------------------------
# Alignment
# ---------------------------------------------------------------
# Standard 5-point reference landmarks for a 112x112 aligned face
# (left eye, right eye, nose tip, mouth-left, mouth-right) as used
# by InsightFace / ArcFace training pipelines.
REFERENCE_LANDMARKS_112 = [
    [38.2946, 51.6963],
    [73.5318, 51.5014],
    [56.0252, 71.7366],
    [41.5493, 92.3655],
    [70.7299, 92.2041],
]

# ---------------------------------------------------------------
# Quality assessment
# ---------------------------------------------------------------
# Empirical thresholds that map raw signals onto 0-100 quality scales
BLUR_VARIANCE_MAX = 100.0          # Laplacian variance considered "crystal clear"
BRIGHTNESS_IDEAL_MIN = 70.0        # 0-255 mean luminance lower bound of ideal face
BRIGHTNESS_IDEAL_MAX = 200.0       # upper bound of ideal face
MIN_FACE_EDGE = 32                 # smallest crop dimension (px) that is not "tiny"
MIN_DET_CONFIDENCE = 0.30          # detection confidence floor for quality scoring
PITCH_LIMIT_DEG = 20.0
YAW_LIMIT_DEG = 30.0
ROLL_LIMIT_DEG = 20.0

# Weighted quality composition (sums to 1.0)
QUALITY_WEIGHTS = {
    "sharpness": 0.30,
    "brightness": 0.15,
    "resolution": 0.15,
    "pose": 0.25,
    "detection": 0.15,
}

# Eye-openness heuristic (texture/gradient energy inside eye windows)
EYE_OPENNESS_MAX = 8.0            # mean gradient magnitude considered "fully open"
EYE_OPENNESS_CLOSED_THRESHOLD = 1.6  # both eyes below this => flagged closed

# Multi-face overlap gate (IoU between two detected faces)
OVERLAP_IOU_THRESHOLD = 0.5

# ---------------------------------------------------------------
# Similarity
# ---------------------------------------------------------------
SIMILARITY_METRIC_COSINE = "cosine"
SIMILARITY_METRIC_EUCLIDEAN = "euclidean"

SIMILARITY_METRICS = (SIMILARITY_METRIC_COSINE, SIMILARITY_METRIC_EUCLIDEAN)

# Default match thresholds when the caller does not provide one
DEFAULT_COSINE_THRESHOLD = 0.55
DEFAULT_EUCLIDEAN_THRESHOLD = 1.35

# ---------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------
SUPPORTED_IMAGE_FORMATS = ("jpg", "jpeg", "png", "webp", "bmp")
ALLOWED_CONTENT_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/bmp": "bmp",
}
MAX_IMAGE_BYTES = 20 * 1024 * 1024   # 20 MB
MIN_IMAGE_DIMENSION = 10             # smallest edge (px) considered a valid image
MIN_IMAGE_RESOLUTION = 64            # smallest edge (px) required for face processing
MAX_IMAGE_ASPECT_RATIO = 16.0        # reject extreme panoramic/needle images
