"""Central constants for the Historical CCTV Analytics Engine."""

# Frame sampling / scene change
DEFAULT_SAMPLING_INTERVAL = 0.5          # seconds between candidate frames
SCENE_CHANGE_THRESHOLD_DEFAULT = 0.35    # normalized histogram diff gate
MOTION_THRESHOLD_DEFAULT = 0.08          # normalized frame-difference gate

# Tracking (ByteTrack-style; gates tuned for sparse 0.5-1.0s sampling)
TRACK_MAX_MISSED_DEFAULT = 20            # frames before a track is terminated
TRACK_IOU_THRESHOLD_DEFAULT = 0.35       # low-score fallback IoU gate
TRACK_MIN_HITS = 2                       # frames before a track is confirmed
TRACK_ASSOC_GATE_1 = 0.45                # stage-1 (high-score) association gate
TRACK_ASSOC_GATE_2 = 0.65                # stage-2 occlusion-revival gate

# Best-face selection
BEST_FACE_MIN_SIZE = 24                  # smallest face edge kept (px)
BEST_FACE_DEDUP_IOU = 0.6                # overlap gate for duplicate faces

# Processing statuses (stored on videos.processing_status)
STATUS_UPLOADED = "uploaded"
STATUS_QUEUED = "queued"
STATUS_PROCESSING = "processing"
STATUS_PAUSED = "paused"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

ACTIVE_STATUSES = {STATUS_QUEUED, STATUS_PROCESSING, STATUS_PAUSED}