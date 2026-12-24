"""Free model tiers allow few calls a day, so each caller and the whole app have a daily limit."""

import asyncio
import os
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.agent.fallback import places_answer
from app.api import router as chat_router
from app.core.config import settings
from app.main import app
from app.shared import ai_quota
from app.shared.db.session import get_db
from app.shared.integrations import gemini_client

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
CAFES = [{"place_id": "a", "name": "My Green Coffee", "category": "Coffee shop", "distance_km": 0.156}]


def request(headers=None, host="10.0.0.1"):
    return SimpleNamespace(headers=headers or {}, client=SimpleNamespace(host=host))


def test_a_signed_in_user_is_counted_by_account():
    assert ai_quota.subject_of("u1", request()) == "user:u1"


def test_a_guest_is_counted_by_a_hash_of_the_address():
    first = ai_quota.subject_of(None, request({"x-real-ip": "203.0.113.7"}))
    again = ai_quota.subject_of(None, request({"x-forwarded-for": "203.0.113.7, 10.0.0.9"}))
    other = ai_quota.subject_of(None, request(host="203.0.113.8"))
    assert first == again != other
    assert first.startswith("ip:") and "203.0.113.7" not in first


def test_the_daily_limits_are_5_each_and_30_together():
    fields = type(settings).model_fields
    assert fields["ai_daily_limit_per_user"].default == 5
    assert fields["ai_daily_limit_total"].default == 30


def test_the_app_keeps_answering_when_the_counter_cannot_be_reached(caplog):
    assert asyncio.run(ai_quota.consume(None, "user:u1")) is True
    assert "quota" in caplog.text.lower()


def test_no_model_is_called_once_the_quota_is_used_up(monkeypatch):
    called = []
    monkeypatch.setattr(gemini_client, "client", SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(
        generate_content=lambda **kw: called.append(kw)))))

    async def ask():
        ai_quota.block_ai()
        await gemini_client.GeminiClient("first").generate("chào")

    with pytest.raises(ai_quota.AIQuotaExhausted):
        asyncio.run(ask())
    assert not called


def test_the_place_list_says_the_quota_is_used_up():
    listed, ids = places_answer(CAFES, ai_quota.AIQuotaExhausted())
    assert listed.startswith("Đã hết lượt hỏi AI hôm nay") and "My Green Coffee" in listed
    assert ids == ["a"]


def test_with_nothing_found_the_quota_is_explained_instead_of_failing():
    listed, ids = places_answer([], ai_quota.AIQuotaExhausted())
    assert listed.startswith("Đã hết lượt hỏi AI hôm nay") and ids == []


@pytest.fixture
def client():
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()


def _agents(monkeypatch):
    seen = []

    class Agent:
        def __init__(self, provider, **kwargs):
            seen.append(provider)

        async def chat(self, **kwargs):
            seen.append(ai_quota.ai_blocked())
            return SimpleNamespace(response="answer", tool_results=[], tools_used=[], total_duration_ms=1)

    monkeypatch.setattr(chat_router, "MMCAAgent", Agent)
    monkeypatch.setattr(chat_router, "ReActAgent", None)
    return seen


def _quota(monkeypatch, allowed):
    async def consume(db, subject):
        return allowed

    monkeypatch.setattr(ai_quota, "consume", consume)


def test_chat_uses_the_model_while_there_is_quota(client, monkeypatch):
    seen = _agents(monkeypatch)
    _quota(monkeypatch, True)
    assert client.post("/api/v1/chat", json={"message": "hi"}).status_code == 200
    assert seen == ["Google", False]


def test_chat_without_quota_runs_the_simple_agent_with_ai_blocked(client, monkeypatch):
    """ReAct needs the model for its first step, so it could not even search."""
    seen = _agents(monkeypatch)
    _quota(monkeypatch, False)
    monkeypatch.setattr(settings, "megallm_api_key", "k")
    response = client.post("/api/v1/chat", json={"message": "hi", "react_mode": True, "provider": "MegaLLM"})
    assert response.status_code == 200
    assert seen == ["Google", True]


def test_image_search_without_quota_is_refused(client, monkeypatch):
    _quota(monkeypatch, False)
    response = client.post("/api/v1/search/image", files={"image": ("a.png", b"x", "image/png")})
    assert response.status_code == 429
    assert "hết lượt" in response.json()["detail"]


@pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not set")
def test_the_counter_stops_at_both_limits(monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_limit_per_user", 2)
    monkeypatch.setattr(settings, "ai_daily_limit_total", 3)

    async def run():
        engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
        async with async_sessionmaker(engine)() as db:
            await db.execute(text("truncate public.ai_usage"))
            await db.commit()
            answers = [await ai_quota.consume(db, who) for who in ("a", "a", "a", "b", "b")]
            rows = await db.execute(text("select subject, used from public.ai_usage order by subject"))
            return answers, [tuple(row) for row in rows]

    answers, rows = asyncio.run(run())
    assert answers == [True, True, False, True, False]
    # A refused question is counted nowhere
    assert rows == [("a", 2), ("b", 1), ("total", 3)]
