"""Plans and chat history must live in the database: a serverless instance remembers nothing.

Needs a throwaway Postgres with db/schema.sql applied, given as TEST_DATABASE_URL.
"""

import asyncio
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api import router as chat_router
from app.core.config import settings
from app.main import app
from app.planner.models import PlaceInput
from app.planner.service import PlannerService
from app.shared.chat_history import ChatHistoryManager
from app.shared.db.session import get_db

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def sessions():
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def clean():
        async with maker() as db:
            await db.execute(text("truncate public.planner_plans, public.chat_sessions"))
            await db.commit()

    asyncio.run(clean())
    yield maker


def place(name: str, lat: float, lng: float) -> PlaceInput:
    return PlaceInput(place_id=name, name=name, lat=lat, lng=lng)


BEACH = place("beach", 16.0600, 108.2460)
BRIDGE = place("bridge", 16.0610, 108.2270)
MARBLE = place("marble", 16.0030, 108.2640)


async def test_another_instance_sees_the_plan_and_every_change(sessions):
    async with sessions() as db:
        plan = await PlannerService().create_plan(db, "u1", "Da Nang")
        for spot in (BEACH, MARBLE, BRIDGE):
            await PlannerService().add_place(db, "u1", plan.plan_id, spot)

    async with sessions() as db:
        saved = await PlannerService().get_plan(db, "u1", plan.plan_id)
        assert [i.name for i in saved.items] == ["beach", "marble", "bridge"]
        assert saved.name == "Da Nang" and saved.total_distance_km > 0

        ids = [i.item_id for i in saved.items]
        assert await PlannerService().reorder_places(db, "u1", plan.plan_id, ids[::-1])
        assert await PlannerService().replace_place(db, "u1", plan.plan_id, ids[0], place("market", 16.068, 108.224))
        assert await PlannerService().remove_place(db, "u1", plan.plan_id, ids[1])

    async with sessions() as db:
        saved = await PlannerService().get_plan(db, "u1", plan.plan_id)
        assert [i.name for i in saved.items] == ["bridge", "market"]
        assert [i.order for i in saved.items] == [1, 2]
        await PlannerService().optimize_plan(db, "u1", plan.plan_id)

    async with sessions() as db:
        assert (await PlannerService().get_plan(db, "u1", plan.plan_id)).is_optimized


async def test_plans_belong_to_their_owner(sessions):
    service = PlannerService()
    async with sessions() as db:
        first = await service.create_plan(db, "u1", "one")
        await service.create_plan(db, "u1", "two")

        assert await service.get_plan(db, "u2", first.plan_id) is None
        assert await service.delete_plan(db, "u2", first.plan_id) is False
        assert await service.add_place(db, "u2", first.plan_id, BEACH) is None
        assert [p.name for p in await service.get_user_plans(db, "u1")] == ["one", "two"]
        assert await service.delete_plan(db, "u1", first.plan_id) is True
        assert [p.name for p in await service.get_user_plans(db, "u1")] == ["two"]


async def test_places_added_at_the_same_time_are_all_kept(sessions):
    async with sessions() as db:
        plan = await PlannerService().create_plan(db, "u1")

    async def add(spot):
        async with sessions() as db:
            await PlannerService().add_place(db, "u1", plan.plan_id, spot)

    await asyncio.gather(add(BEACH), add(BRIDGE), add(MARBLE))

    async with sessions() as db:
        saved = await PlannerService().get_plan(db, "u1", plan.plan_id)
    assert sorted(i.name for i in saved.items) == ["beach", "bridge", "marble"]
    assert sorted(i.order for i in saved.items) == [1, 2, 3]


async def test_chat_history_survives_and_keeps_only_the_newest_messages(sessions):
    async with sessions() as db:
        for n in range(5):
            await ChatHistoryManager(max_messages_per_session=3).add_message(db, "u1", "user", f"m{n}")

    async with sessions() as db:
        history = ChatHistoryManager()
        assert [m.content for m in await history.get_messages(db, "u1")] == ["m2", "m3", "m4"]
        assert await history.get_history(db, "u1", max_messages=2) == "User: m3\nUser: m4"


async def test_chat_keeps_the_newest_sessions_and_clears_them(sessions):
    history = ChatHistoryManager(max_sessions_per_user=3)
    async with sessions() as db:
        for session_id in ("a", "b", "c", "d"):
            await history.add_message(db, "u1", "user", "hi", session_id)
        await history.add_message(db, "u2", "user", "hi", "a")

        assert await history.get_session_ids(db, "u1") == ["b", "c", "d"]
        assert await history.get_messages(db, "u1", "never-used") == []

        await history.clear_session(db, "u1", "b")
        assert await history.get_session_ids(db, "u1") == ["c", "d"]
        await history.clear_all_sessions(db, "u1")
        assert await history.get_session_ids(db, "u1") == []
        assert await history.get_session_ids(db, "u2") == ["a"]


@pytest.fixture
def client(sessions):
    async def database():
        async with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = database
    yield TestClient(app)
    app.dependency_overrides.clear()


def signed_in(user_id: str) -> dict:
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    token = jwt.encode({"user_id": user_id, "exp": expires}, settings.jwt_secret, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def test_planner_endpoints_read_back_what_they_wrote(client):
    headers = signed_in("u1")
    plan_id = client.post("/api/v1/planner/create", headers=headers, json={"name": "Trip"}).json()["plan_id"]
    added = client.post(f"/api/v1/planner/{plan_id}/add", headers=headers, json={"place": BEACH.model_dump()})
    assert added.status_code == 200

    assert client.get(f"/api/v1/planner/{plan_id}", headers=headers).json()["plan"]["items"][0]["name"] == "beach"
    assert [p["plan_id"] for p in client.get("/api/v1/planner/user/plans", headers=headers).json()] == [plan_id]
    assert client.delete(f"/api/v1/planner/{plan_id}", headers=headers).status_code == 200
    assert client.get(f"/api/v1/planner/{plan_id}", headers=headers).status_code == 404


def test_chat_endpoints_remember_the_conversation(client, monkeypatch):
    seen_history = []

    class Agent:  # stands in for Gemini
        def __init__(self, **kwargs):
            pass

        async def chat(self, history=None, **kwargs):
            seen_history.append(history)
            return SimpleNamespace(response="answer", tool_results=[], tools_used=[], total_duration_ms=1)

    monkeypatch.setattr(chat_router, "MMCAAgent", Agent)
    headers = signed_in("u1")
    for message in ("first", "second"):
        assert client.post("/api/v1/chat", headers=headers, json={"message": message}).status_code == 200

    assert seen_history[1] == "User: first\nAssistant: answer"
    messages = client.get("/api/v1/chat/messages/u1", headers=headers).json()["messages"]
    assert [m["content"] for m in messages] == ["first", "answer", "second", "answer"]
    assert client.get("/api/v1/chat/history/u1", headers=headers).json()["message_count"] == 4
    client.post("/api/v1/chat/clear", headers=headers, json={"user_id": "u1"})
    assert client.get("/api/v1/chat/messages/u1", headers=headers).json()["messages"] == []
