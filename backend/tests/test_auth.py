from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api import router as chat_router
from app.auth import controls
from app.core.config import settings
from app.main import app
from app.shared.db.session import get_db

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"
ITINERARY = "33333333-3333-3333-3333-333333333333"


def token(user_id=USER_A, *, expires_in=3600, secret=None, **claims):
    payload = {"user_id": user_id, "exp": datetime.now(timezone.utc) + timedelta(seconds=expires_in), **claims}
    if user_id is None:
        del payload["user_id"]
    return jwt.encode(payload, secret or settings.jwt_secret, algorithm="HS256")


def bearer(**kwargs):
    return {"Authorization": f"Bearer {token(**kwargs)}"}


class FakeResult:
    def fetchone(self):
        return None

    def fetchall(self):
        return []


class FakeDB:
    def __init__(self):
        self.calls = []

    async def execute(self, sql, params=None):
        self.calls.append((str(sql), params or {}))
        return FakeResult()

    async def commit(self):
        pass

    async def rollback(self):
        pass


@pytest.fixture
def db():
    fake = FakeDB()
    app.dependency_overrides[get_db] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(db):
    return TestClient(app)


PROTECTED = [
    ("GET", "/api/v1/itineraries"),
    ("POST", "/api/v1/itineraries"),
    ("GET", f"/api/v1/itineraries/{ITINERARY}"),
    ("DELETE", f"/api/v1/itineraries/{ITINERARY}"),
    ("GET", "/api/v1/users/me"),
    ("PUT", "/api/v1/users/me"),
    ("GET", f"/api/v1/users/{USER_A}"),
    ("GET", "/api/v1/planner/user/plans"),
    ("POST", "/api/v1/planner/create"),
    ("DELETE", "/api/v1/planner/abc"),
    ("POST", "/api/v1/upload/image"),
    ("GET", f"/api/v1/chat/history/{USER_A}"),
    ("GET", f"/api/v1/chat/messages/{USER_A}"),
    ("POST", "/api/v1/auth/logout"),
]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_protected_routes_need_a_token(client, db, method, path):
    response = client.request(method, path, params={"user_id": USER_A}, json={})
    assert response.status_code == 401
    assert db.calls == []


BAD_HEADERS = [
    {"Authorization": "Bearer not-a-token"},
    {"Authorization": "Bearer undefined"},
    {"Authorization": "Basic abc"},
    {"Authorization": f"Bearer {token(expires_in=-10)}"},
    {"Authorization": f"Bearer {token(secret='x' * 40)}"},
    {"Authorization": f"Bearer {token(user_id=None)}"},
]


@pytest.mark.parametrize("headers", BAD_HEADERS)
def test_a_bad_token_is_never_treated_as_anonymous(client, headers):
    response = client.post("/api/v1/chat", json={"message": "hi"}, headers=headers)
    assert response.status_code == 401
    assert client.get("/api/v1/itineraries", headers=headers).status_code == 401


def test_user_id_in_the_url_is_ignored(client, db):
    response = client.get("/api/v1/itineraries", params={"user_id": USER_B}, headers=bearer())
    assert response.status_code == 200
    assert db.calls[0][1] == {"user_id": USER_A}


def test_another_users_profile_and_history_are_forbidden(client):
    for path in (f"/api/v1/users/{USER_B}", f"/api/v1/chat/history/{USER_B}", f"/api/v1/chat/messages/{USER_B}"):
        assert client.get(path, headers=bearer()).status_code == 403


def test_deleting_someone_elses_itinerary_removes_nothing(client, db):
    response = client.delete(f"/api/v1/itineraries/{ITINERARY}", headers=bearer())
    assert response.status_code == 404
    assert not any("DELETE FROM itinerary_stops" in sql for sql, _ in db.calls)
    assert all(params.get("user_id") == USER_A for sql, params in db.calls if "DELETE" in sql)


@pytest.fixture
def agent_histories(monkeypatch):
    """Replace the agent and record the history it was given."""
    seen = []

    class FakeAgent:
        def __init__(self, **_):
            pass

        async def chat(self, message, db, image_url=None, history=None):
            seen.append(history or "")
            return SimpleNamespace(response="ok", tool_results=[], tools_used=[], total_duration_ms=1.0)

    class MemoryHistory:
        """Stands in for the chat_sessions table (covered by test_storage): kept per key."""

        def __init__(self):
            self.messages = {}

        async def add_message(self, db, user_id, role, content, session_id=None):
            self.messages.setdefault((user_id, session_id), []).append(content)

        async def get_history(self, db, user_id, session_id=None, max_messages=10):
            return "\n".join(self.messages.get((user_id, session_id), [])[-max_messages:])

    monkeypatch.setattr(chat_router, "MMCAAgent", FakeAgent)
    monkeypatch.setattr(chat_router, "chat_history", MemoryHistory())
    return seen


def test_anonymous_visitors_do_not_share_history(client, agent_histories):
    def say(message, session_id):
        body = {"message": message, "session_id": session_id, "user_id": USER_A}
        response = client.post("/api/v1/chat", json=body)
        assert response.status_code == 200
        assert response.json()["user_id"] == "anonymous"

    say("secret-one", "browser-one")
    say("hello", "browser-two")
    say("secret-default", "default")
    say("hello", "default")
    say("again", "browser-one")

    assert "secret-one" not in agent_histories[1]
    assert "secret-default" not in agent_histories[3]
    assert "secret-one" in agent_histories[4]


def google(token_info, user_info=None):
    def handler(request):
        if "tokeninfo" in request.url.path:
            return httpx.Response(200, json=token_info)
        return httpx.Response(200, json=user_info or {"email": "a@example.com", "email_verified": True})

    return lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_google_token_for_another_app_is_refused(monkeypatch):
    monkeypatch.setattr(controls, "_http_client", google({"aud": "someone-else.apps.googleusercontent.com"}))
    with pytest.raises(HTTPException) as error:
        await controls.verify_google_token("t")
    assert error.value.status_code == 401


async def test_unverified_google_email_is_refused(monkeypatch):
    fake = google({"aud": settings.google_client_id}, {"email": "a@example.com", "email_verified": False})
    monkeypatch.setattr(controls, "_http_client", fake)
    with pytest.raises(HTTPException) as error:
        await controls.verify_google_token("t")
    assert error.value.status_code == 401


async def test_google_token_for_our_app_is_accepted(monkeypatch):
    monkeypatch.setattr(controls, "_http_client", google({"aud": settings.google_client_id}))
    assert (await controls.verify_google_token("t"))["email"] == "a@example.com"
