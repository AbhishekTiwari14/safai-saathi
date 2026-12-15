from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"status": "ok"}


def test_obsolete_smoke_langgraph_removed():
    response = client.get("/smoke/langgraph")
    assert response.status_code == 404
