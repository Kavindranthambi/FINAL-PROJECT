class DomainException(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)

class AuthenticationError(DomainException):
    def __init__(self, message: str = "Invalid credentials or token"):
        super().__init__(message=message, status_code=401)

class AuthorizationError(DomainException):
    def __init__(self, message: str = "Insufficient permissions to perform this action"):
        super().__init__(message=message, status_code=403)

class NotFoundError(DomainException):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message=message, status_code=404)

class ValidationError(DomainException):
    def __init__(self, message: str = "Validation failed"):
        super().__init__(message=message, status_code=422)

# =============================================================
# AI Face Processing Engine Exceptions (Sprint 3)
# =============================================================

class AIPipelineError(DomainException):
    """Base error for the AI face processing pipeline."""
    def __init__(self, message: str = "AI face processing failed", status_code: int = 500):
        super().__init__(message=message, status_code=status_code)

class InvalidImageError(AIPipelineError):
    def __init__(self, message: str = "Invalid image data"):
        super().__init__(message=message, status_code=400)

class UnsupportedFormatError(InvalidImageError):
    def __init__(self, message: str = "Unsupported image format"):
        super().__init__(message=message)

class CorruptedImageError(InvalidImageError):
    def __init__(self, message: str = "Image file is corrupted or cannot be decoded"):
        super().__init__(message=message)

class NoFaceFoundError(AIPipelineError):
    def __init__(self, message: str = "No face detected in the provided image"):
        super().__init__(message=message, status_code=404)

class MultipleFacesError(AIPipelineError):
    def __init__(self, message: str = "Multiple faces detected; exactly one face is required"):
        super().__init__(message=message, status_code=409)

class LowQualityImageError(AIPipelineError):
    def __init__(self, message: str = "Detected face is below the minimum quality threshold"):
        super().__init__(message=message, status_code=422)

class ModelLoadError(AIPipelineError):
    def __init__(self, message: str = "Failed to load AI model weights"):
        super().__init__(message=message, status_code=503)

class EmbeddingNotFoundError(AIPipelineError):
    def __init__(self, message: str = "Embedding record not found"):
        super().__init__(message=message, status_code=404)

# =============================================================
# Historical CCTV Analytics Engine Exceptions (Sprint 4)
# =============================================================

class CCTVFileError(DomainException):
    """Base error for CCTV video file handling."""
    def __init__(self, message: str = "CCTV file error", status_code: int = 400):
        super().__init__(message=message, status_code=status_code)

class InvalidFileTypeError(CCTVFileError):
    def __init__(self, message: str = "Unsupported video format"):
        super().__init__(message=message, status_code=415)

class FileTooLargeError(CCTVFileError):
    def __init__(self, message: str = "Video exceeds the maximum allowed size"):
        super().__init__(message=message, status_code=413)

class VideoAlreadyExistsError(CCTVFileError):
    def __init__(self, message: str = "A video with identical content already exists",
                 video_id: int = 0):
        self.video_id = video_id
        super().__init__(message=message, status_code=409)

class VideoNotProcessedError(CCTVFileError):
    def __init__(self, message: str = "Video has not been processed yet"):
        super().__init__(message=message, status_code=409)

class ProcessingConflictError(CCTVFileError):
    def __init__(self, message: str = "Conflict in video processing state"):
        super().__init__(message=message, status_code=409)

# =============================================================
# Live Camera Monitoring Engine Exceptions (Sprint 5)
# =============================================================

class LiveCameraError(DomainException):
    """Base error for the live camera engine. Carries a machine code."""
    def __init__(self, message: str = "Live camera error", status_code: int = 500,
                 code: str = "CAMERA_ERROR"):
        self.code = code
        super().__init__(message=message, status_code=status_code)

class CameraNotFoundError(LiveCameraError):
    def __init__(self, message: str = "Camera not found"):
        super().__init__(message=message, status_code=404, code="CAMERA_NOT_FOUND")

class CameraPermissionDeniedError(LiveCameraError):
    def __init__(self, message: str = "Camera permission denied"):
        super().__init__(message=message, status_code=403, code="CAMERA_PERMISSION_DENIED")

class StreamUnavailableError(LiveCameraError):
    def __init__(self, message: str = "Camera stream is unavailable"):
        super().__init__(message=message, status_code=503, code="STREAM_UNAVAILABLE")

class InvalidRtspUrlError(LiveCameraError):
    def __init__(self, message: str = "Invalid RTSP URL"):
        super().__init__(message=message, status_code=422, code="INVALID_RTSP_URL")

class FrameReadFailedError(LiveCameraError):
    def __init__(self, message: str = "Failed to read a frame from the camera"):
        super().__init__(message=message, status_code=502, code="FRAME_READ_FAILED")

class CameraAlreadyInUseError(LiveCameraError):
    def __init__(self, message: str = "Camera is already in use"):
        super().__init__(message=message, status_code=409, code="CAMERA_ALREADY_IN_USE")

class UnsupportedCameraError(LiveCameraError):
    def __init__(self, message: str = "Camera type is not supported"):
        super().__init__(message=message, status_code=422, code="UNSUPPORTED_CAMERA")

class AlertNotFoundError(LiveCameraError):
    def __init__(self, message: str = "Alert not found"):
        super().__init__(message=message, status_code=404, code="ALERT_NOT_FOUND")

class CameraDisabledError(LiveCameraError):
    def __init__(self, message: str = "Camera is disabled"):
        super().__init__(message=message, status_code=409, code="CAMERA_DISABLED")
