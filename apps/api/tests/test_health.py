from fastapi.testclient import TestClient

from localmate.main import app


def test_liveness() -> None:
    response = TestClient(app).get("/health/live", headers={"X-Correlation-ID": "test-id"})
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Correlation-ID"] == "test-id"
