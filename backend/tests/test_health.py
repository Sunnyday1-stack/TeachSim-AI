from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "TeachSim AI",
        "version": "0.1.0",
    }


def test_health_rejects_post() -> None:
    response = client.post("/api/health")

    assert response.status_code == 405
