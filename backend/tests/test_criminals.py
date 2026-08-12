import pytest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_login_and_get_criminals():
    # Login as investigator
    login_resp = client.post("/api/v1/auth/login", json={
        "email": "investigator@thirdeye.gov",
        "password": "Investigator#2026"
    })
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch Criminal Statistics
    stats_resp = client.get("/api/v1/criminals/statistics", headers=headers)
    assert stats_resp.status_code == 200
    assert "total_criminals" in stats_resp.json()

    # Fetch Criminal List
    list_resp = client.get("/api/v1/criminals?page=1&size=10", headers=headers)
    assert list_resp.status_code == 200
    assert "items" in list_resp.json()
