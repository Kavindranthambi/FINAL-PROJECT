"""
Integration tests for the Face Processing API using a patched AI layer.

The heavy InsightFace models are replaced with a FakeFaceService so the
tests exercise the full FastAPI stack (auth middleware, validators,
service orchestration, repository, index) without GPU/weights.
"""
import io
import numpy as np
import pytest

from backend.ai.face_engine.models.schemas import (
    ComparisonResult,
    FaceBox,
    FaceDetection,
    FaceEmbedding,
    FaceLandmarks,
    FaceQuality,
    Point,
    PoseAngles,
    vector_l2_norm,
)


# ----------------------------------------------------------------------
# Fakes
# ----------------------------------------------------------------------
class FakeFaceService:
    """Drop-in replacement for backend.ai.face_engine.services.face_service.FaceService."""

    class _Detector:
        model_name = "fake-detector"

    class _Embedder:
        model_name = "fake-arcface-512"

    def __init__(self, *args, **kwargs):
        self.detector = self._Detector()
        self.embedding_generator = self._Embedder()

    fake_detection = FaceDetection(
        face_id=0,
        box=FaceBox(x=10, y=10, width=80, height=100),
        confidence=0.97,
        landmarks=FaceLandmarks(
            left_eye=Point(30, 40), right_eye=Point(60, 40),
            nose=Point(45, 60), mouth_left=Point(35, 80), mouth_right=Point(55, 80),
        ),
        detection_model="fake-detector",
    )

    fake_embedding = FaceEmbedding(
        vector=vector_l2_norm(np.linspace(0.1, 1.0, 512).astype(np.float32)),
        model_name="fake-arcface-512",
        dimension=512,
    )

    def decode_image(self, data, content_type=None):
        import cv2
        buf = np.frombuffer(data, dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if img is None:
            from backend.utils.exceptions import CorruptedImageError
            raise CorruptedImageError("corrupt")
        return img

    def encode_image(self, image, fmt="jpg", quality=95):
        import cv2
        ok, buf = cv2.imencode(f".{fmt}", image)
        return buf.tobytes() if ok else b""

    def detect_faces(self, image, min_confidence=None):
        return [self.fake_detection]

    def detect_single_face(self, image, enforce_single=True, min_confidence=None):
        return self.fake_detection

    def align_face(self, image, detection):
        from backend.ai.face_engine.models.schemas import AlignedFace
        import cv2
        x, y, w, h = 10, 10, 80, 100
        crop = image[y:y+h, x:x+w]
        resized = cv2.resize(crop, (112, 112))
        return AlignedFace(
            face_id=0, image=resized,
            transform_matrix=np.eye(2, 3), source_box=detection.box,
        )

    def align_faces(self, image, detections):
        return [self.align_face(image, d) for d in detections]

    def assess_quality(self, image, detection, aligned=None):
        return self._quality()

    def assess_quality_batch(self, image, detections, aligned_faces=None):
        return [self._quality() for _ in detections]

    @staticmethod
    def _quality():
        return FaceQuality(
            score=95.0, blur_score=98.0, sharpness=60.0, brightness=150.0,
            brightness_score=100.0, resolution=100, resolution_score=100.0,
            pose=PoseAngles(0, 0, 0), pose_score=100.0,
            detection_confidence=0.97, detection_score=100.0,
            is_occluded=False, is_tiny=False, is_low_light=False, is_blurred=False,
        )

    def crop_face(self, image, detection, margin_ratio=0.15):
        import cv2
        h, w = image.shape[:2]
        x1, y1 = max(0, int(detection.box.x)), max(0, int(detection.box.y))
        x2, y2 = min(w, int(detection.box.width + x1)), min(h, int(detection.box.height + y1))
        return image[y1:y2, x1:x2]

    def extract_faces(self, image, detections, margin_ratio=0.15):
        return [self.crop_face(image, d) for d in detections]

    def save_face(self, image, detection=None, output_dir=None, fmt="jpg", quality=92, filename=None):
        import os, tempfile
        path = os.path.join(tempfile.gettempdir(), "fake_face.jpg")
        with open(path, "wb") as fh:
            fh.write(self.encode_image(self.crop_face(image, detection)))
        with open(path, "rb") as fh:
            payload = fh.read()
        return path, payload

    def load_face(self, path):
        return np.full((112, 112, 3), 128, dtype=np.uint8)

    def generate_embedding(self, aligned_face):
        return self.fake_embedding

    def generate_embeddings(self, aligned_faces):
        return [self.fake_embedding for _ in aligned_faces]

    def compare_faces(self, a, b, metric="cosine", threshold=None):
        vec_a = vector_l2_norm(np.asarray(a, dtype=np.float32))
        vec_b = vector_l2_norm(np.asarray(b, dtype=np.float32))
        score = float(np.dot(vec_a, vec_b))
        return ComparisonResult(
            similarity_score=score, confidence=0.99,
            metric=metric, threshold=threshold or 0.55, is_match=score >= (threshold or 0.55),
        )

    def process_image(self, image, compute_embeddings=True, min_quality=None, enforce_single=False):
        det = self.fake_detection
        aligned = self.align_face(image, det)
        return {
            "detections": [det],
            "qualities": [self._quality()],
            "aligned_faces": [aligned],
            "embeddings": [self.fake_embedding] if compute_embeddings else [],
            "crops": [self.crop_face(image, det)],
            "model_info": {
                "detector": "fake-detector",
                "recognition": "fake-arcface-512",
                "device": "cpu",
            },
            "timings_ms": {"total": 1.0},
        }

    def check_duplicate(self, embeddings, existing_vectors, threshold=None):
        return [False] * len(embeddings)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture
def auth_headers():
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "investigator@thirdeye.gov", "password": "Investigator#2026"},
    )
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api_client(monkeypatch):
    import backend.services.face_engine_service as service_module
    monkeypatch.setattr(service_module, "FaceService", FakeFaceService)
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)


def jpeg_buf(name="test.jpg"):
    """A valid tiny JPEG to send through the multipart API."""
    img = np.full((100, 100, 3), 128, dtype=np.uint8)
    import cv2
    ok, encoded = cv2.imencode(".jpg", img)
    return name, encoded.tobytes(), "image/jpeg"


class TestAuth:
    def test_endpoints_require_auth(self, api_client):
        r = api_client.post("/api/v1/face/detect", files=[("file", jpeg_buf())])
        assert r.status_code in (401, 422)


class TestDetectEndpoint:
    def test_detect_ok(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/detect", headers=auth_headers, files=[("file", jpeg_buf())]
        )
        assert r.status_code == 200
        body = r.json()
        assert body["face_count"] == 1
        face = body["faces"][0]
        assert face["box"]["width"] == 80
        assert face["quality"]["score"] == 95.0

    def test_unsupported_format_rejected(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/detect", headers=auth_headers,
            files=[("file", ("x.gif", b"GIF89a", "image/gif"))],
        )
        assert r.status_code == 400


class TestIndexEndpoint:
    def test_index_embedding(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/index", headers=auth_headers,
            data={"criminal_id": 1}, files=[("file", jpeg_buf())],
        )
        assert r.status_code == 201
        body = r.json()
        assert body["id"] >= 1
        assert body["criminal_id"] == 1

    def test_index_requires_existing_criminal(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/index", headers=auth_headers,
            data={"criminal_id": 99999}, files=[("file", jpeg_buf())],
        )
        assert r.status_code == 422


class TestSearchEndpoint:
    def test_search_by_embedding(self, api_client, auth_headers):
        embedding = FakeFaceService.fake_embedding.vector_list
        r = api_client.get(
            "/api/v1/face/search", headers=auth_headers,
            params={"embedding": str(embedding), "top_k": 5},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["total_scanned"] >= 1

    def test_search_requires_query(self, api_client, auth_headers):
        r = api_client.get("/api/v1/face/search", headers=auth_headers)
        assert r.status_code == 422

    def test_search_by_image(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/search", headers=auth_headers,
            data={"top_k": 3}, files=[("file", jpeg_buf())],
        )
        assert r.status_code == 200


class TestQualityEndpoint:
    def test_quality_ok(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/quality", headers=auth_headers, files=[("file", jpeg_buf())]
        )
        assert r.status_code == 200
        assert r.json()["faces"][0]["quality"]["is_blurred"] is False


class TestCompareEndpoint:
    def test_compare_two_images(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/compare", headers=auth_headers,
            data={"metric": "cosine"},
            files=[("file_a", jpeg_buf("a.jpg")), ("file_b", jpeg_buf("b.jpg"))],
        )
        assert r.status_code == 200
        body = r.json()
        assert body["is_match"] is True  # same fake embedding
        assert body["similarity_score"] == 1.0

    def test_compare_requires_input(self, api_client, auth_headers):
        r = api_client.post("/api/v1/face/compare", headers=auth_headers, data={})
        assert r.status_code == 422


class TestExtractEndpoint:
    def test_extract_ok(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/extract", headers=auth_headers,
            data={"save_to_disk": "false"}, files=[("file", jpeg_buf())],
        )
        assert r.status_code == 200
        assert r.json()["face_count"] == 1


class TestIndexManagement:
    def test_index_stats(self, api_client, auth_headers):
        r = api_client.get("/api/v1/face/index/stats", headers=auth_headers)
        assert r.status_code == 200
        assert "total_embeddings" in r.json()

    def test_list_records(self, api_client, auth_headers):
        r = api_client.get("/api/v1/face/index", headers=auth_headers)
        assert r.status_code == 200

    def test_rebuild(self, api_client, auth_headers):
        r = api_client.post("/api/v1/face/index/rebuild", headers=auth_headers)
        assert r.status_code == 200

    def test_delete_record_bad_id(self, api_client, auth_headers):
        r = api_client.delete("/api/v1/face/index/999999", headers=auth_headers)
        assert r.status_code == 404


class TestPreprocessEndpoint:
    def test_preprocess_ok(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/preprocess", headers=auth_headers,
            data={"gamma": "0.8", "equalize": "true"},
            files=[("file", jpeg_buf())],
        )
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert body["input_size"] == {"width": 100, "height": 100}
        assert body["params"]["gamma"] == 0.8
        assert body["params"]["equalize"] is True
        assert body["image_base64"]

    def test_preprocess_invalid_gamma_rejected(self, api_client, auth_headers):
        r = api_client.post(
            "/api/v1/face/preprocess", headers=auth_headers,
            data={"gamma": "99"}, files=[("file", jpeg_buf())],
        )
        assert r.status_code == 422


class TestDeleteEndpoint:
    def test_delete_requires_embedding_id(self, api_client, auth_headers):
        r = api_client.delete("/api/v1/face/delete", headers=auth_headers)
        assert r.status_code == 422

    def test_delete_missing_record_404(self, api_client, auth_headers):
        r = api_client.delete("/api/v1/face/delete", headers=auth_headers,
                              params={"embedding_id": 999999})
        assert r.status_code == 404

    def test_delete_created_record(self, api_client, auth_headers):
        created = api_client.post(
            "/api/v1/face/index", headers=auth_headers,
            data={"criminal_id": 1}, files=[("file", jpeg_buf())],
        )
        assert created.status_code == 201
        emb_id = created.json()["id"]
        r = api_client.delete("/api/v1/face/delete", headers=auth_headers,
                              params={"embedding_id": emb_id})
        assert r.status_code == 200
        assert r.json()["success"] is True
        gone = api_client.get(f"/api/v1/face/index/{emb_id}", headers=auth_headers)
        assert gone.status_code == 404


class TestStatusEndpoint:
    def test_face_status(self, api_client, auth_headers):
        r = api_client.get("/api/v1/face/status", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert body["model_pack"] == "buffalo_l"