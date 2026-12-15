import pytest
from fastapi.testclient import TestClient

from app.graph_smoke import run_smoke
from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {"status": "ok"}


def test_http_graph_smoke():
    response = client.get("/smoke/langgraph", params={"completion": "complete"})
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "branch": "flag_pending"}


@pytest.mark.parametrize(
    ("completion", "branch"),
    [("partial", "flag_pending"), ("complete", "ready_for_review")],
)
def test_compiled_graph_routes_both_branches(completion, branch):
    assert run_smoke(completion) == branch
