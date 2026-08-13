# models package
# Importing all ORM models here guarantees `Base.metadata.create_all`
# sees every table regardless of import order at startup.
from backend.models.cctv import (
    FrameRecord,
    HistoricalEmbeddingRecord,
    HistoricalFaceRecord,
    TrackedPersonRecord,
    VideoRecord,
)
from backend.models.criminal import CrimeCategory, Criminal, CriminalImage
from backend.models.face_embedding import EmbeddingMetadataRecord, FaceEmbeddingRecord
from backend.models.live_camera import (
    AlertRecord,
    CameraRecord,
    CameraSessionRecord,
    LiveEmbeddingRecord,
    LiveFaceRecord,
    LiveMatchRecord,
    LiveTrackRecord,
)
from backend.models.processing_log import ProcessingLogRecord
from backend.models.user import ActivityLog, Permission, RefreshToken, Role, User

__all__ = [
    "ActivityLog",
    "AlertRecord",
    "CameraRecord",
    "CameraSessionRecord",
    "CrimeCategory",
    "Criminal",
    "CriminalImage",
    "EmbeddingMetadataRecord",
    "FaceEmbeddingRecord",
    "FrameRecord",
    "HistoricalEmbeddingRecord",
    "HistoricalFaceRecord",
    "LiveEmbeddingRecord",
    "LiveFaceRecord",
    "LiveMatchRecord",
    "LiveTrackRecord",
    "Permission",
    "ProcessingLogRecord",
    "RefreshToken",
    "Role",
    "TrackedPersonRecord",
    "User",
    "VideoRecord",
]
