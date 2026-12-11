from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "ReqPilot"


def test_health_never_exposes_the_key():
    body = client.get("/api/health").json()

    assert set(body) == {"status", "app", "gemini_configured"}
    assert isinstance(body["gemini_configured"], bool)
