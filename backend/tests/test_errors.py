"""Failures must reach the browser as errors it can read, without internal details."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.genai.errors import ClientError

from app.api import router as chat_router
from app.main import app
from app.shared.db.session import get_db

ORIGIN = {"Origin": "http://localhost:5173"}
SECRET_DETAIL = "API key not valid"


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def agent_that_raises(error):
    class Agent:
        def __init__(self, **kwargs):
            pass

        async def chat(self, **kwargs):
            raise error

    return Agent


def chat(client, **extra):
    return client.post("/api/v1/chat", headers=ORIGIN, json={"message": "hi", **extra})


def test_ai_provider_failure_is_a_readable_502(client, monkeypatch):
    error = ClientError(400, {"error": {"code": 400, "message": SECRET_DETAIL}})
    monkeypatch.setattr(chat_router, "MMCAAgent", agent_that_raises(error))

    response = chat(client)

    assert response.status_code == 502
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert SECRET_DETAIL not in response.text


def test_unexpected_crash_keeps_cors_headers(client, monkeypatch):
    monkeypatch.setattr(chat_router, "MMCAAgent", agent_that_raises(RuntimeError("boom-internal")))

    response = chat(client)

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert "boom-internal" not in response.text


def test_react_failure_is_not_reported_as_success(client, monkeypatch):
    class Agent:
        def __init__(self, **kwargs):
            pass

        async def run(self, **kwargs):
            state = SimpleNamespace(error=SECRET_DETAIL, selected_place_ids=[], context={}, total_duration_ms=1)
            return f"Xin lỗi: {SECRET_DETAIL}", state

        def to_workflow(self, state):
            return SimpleNamespace(to_dict=lambda: {})

    monkeypatch.setattr(chat_router, "ReActAgent", Agent)

    response = chat(client, react_mode=True)

    assert response.status_code == 502
    assert SECRET_DETAIL not in response.text
