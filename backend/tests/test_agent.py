"""Agent tests: multi-turn ordering, confirmation gate, clarification, isolation."""

from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Restaurant
from scripts.ingest import SOURCE_DIR, ingest_all


@pytest.fixture(scope="module")
def seeded_db_url(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("agent")
    db_url = f"sqlite+aiosqlite:///{tmp}/agent.db"

    async def _setup():
        engine = create_async_engine(db_url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )
        async with factory() as session:
            await ingest_all(session, SOURCE_DIR)
        async with factory() as session:
            import datetime as _dt
            await session.execute(
                update(Restaurant).values(
                    opens_at=_dt.time(0, 0, 0),
                    closes_at=_dt.time(23, 59, 59),
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(_setup())
    return db_url


@pytest_asyncio.fixture
async def client(seeded_db_url, monkeypatch):
    engine = create_async_engine(seeded_db_url)
    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    import app.mcp.auth as mcp_auth
    import app.mcp.tools as mcp_tools

    monkeypatch.setattr(mcp_auth, "AsyncSessionLocal", factory)
    monkeypatch.setattr(mcp_tools, "AsyncSessionLocal", factory)

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await engine.dispose()


async def _make_user(
    client,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 1000,
) -> dict[str, str]:
    r = await client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def _chat(client, headers, message: str, session_id: str | None = None):
    body = {"message": message}
    if session_id:
        body["session_id"] = session_id
    return await client.post("/api/agent/chat", json=body, headers=headers)


async def test_agent_requires_auth(client):
    r = await client.post("/api/agent/chat", json={"message": "hi"})
    assert r.status_code == 401


async def test_ambiguous_request_asks_clarification(client):
    headers = await _make_user(client)
    r = await _chat(client, headers, "something nice")
    assert r.status_code == 200
    data = r.json()
    assert data["tool_calls"] == []
    assert "?" in data["reply"]


async def test_full_order_stops_at_preview(client):
    headers = await _make_user(client, diet="veg")
    r = await _chat(client, headers, "order something spicy veg under 300")
    assert r.status_code == 200
    data = r.json()

    tools = [t["tool"] for t in data["tool_calls"]]
    assert "search_restaurants" in tools
    assert "get_menu" in tools
    assert "add_to_cart" in tools
    assert "preview_order" in tools
    assert "place_order" not in tools
    assert data["pending_confirmation"] is not None
    assert "yes" in data["reply"].lower() or "confirm" in data["reply"].lower()


async def test_confirmation_places_order(client):
    headers = await _make_user(client, diet="veg")
    turn1 = await _chat(client, headers, "order something spicy veg under 300")
    sid = turn1.json()["session_id"]
    assert turn1.json()["pending_confirmation"] is not None

    turn2 = await _chat(client, headers, "yes", session_id=sid)
    assert turn2.status_code == 200
    data = turn2.json()
    tools = [t["tool"] for t in data["tool_calls"]]
    assert "place_order" in tools
    assert "placed" in data["reply"].lower()
    assert data["pending_confirmation"] is None


async def test_no_does_not_place_order(client):
    headers = await _make_user(client, diet="veg")
    turn1 = await _chat(client, headers, "order something spicy veg under 300")
    sid = turn1.json()["session_id"]

    turn2 = await _chat(client, headers, "no", session_id=sid)
    assert turn2.status_code == 200
    tools = [t["tool"] for t in turn2.json()["tool_calls"]]
    assert "place_order" not in tools


async def test_track_after_order(client):
    headers = await _make_user(client, diet="veg")
    t1 = await _chat(client, headers, "order something spicy veg under 300")
    sid = t1.json()["session_id"]
    await _chat(client, headers, "yes", session_id=sid)

    t3 = await _chat(client, headers, "where is my order", session_id=sid)
    assert t3.status_code == 200
    tools = [t["tool"] for t in t3.json()["tool_calls"]]
    assert "track_order" in tools


async def test_cancel_after_order(client):
    headers = await _make_user(client, diet="veg")
    t1 = await _chat(client, headers, "order something spicy veg under 300")
    sid = t1.json()["session_id"]
    await _chat(client, headers, "yes", session_id=sid)

    t3 = await _chat(client, headers, "cancel my order", session_id=sid)
    assert t3.status_code == 200
    tools = [t["tool"] for t in t3.json()["tool_calls"]]
    assert "cancel_order" in tools


async def test_allergen_profile_respected_by_agent(client):
    headers = await _make_user(client, diet="veg", allergens=["peanut"])
    r = await _chat(client, headers, "order something spicy veg under 300")
    assert r.status_code == 200
    data = r.json()
    for tc in data["tool_calls"]:
        if tc["tool"] == "add_to_cart":
            assert tc["args"]["dish_id"] != "D0010"


async def test_two_users_sessions_isolated(client):
    h1 = await _make_user(client, diet="veg")
    h2 = await _make_user(client, diet="veg")

    t1 = await _chat(client, h1, "order something spicy veg under 300")
    sid = t1.json()["session_id"]

    t2 = await _chat(client, h2, "yes", session_id=sid)
    assert t2.status_code == 200
    tools = [t["tool"] for t in t2.json()["tool_calls"]]
    assert "place_order" not in tools


async def test_pending_confirmation_cleared_after_order(client):
    headers = await _make_user(client, diet="veg")
    t1 = await _chat(client, headers, "order something spicy veg under 300")
    sid = t1.json()["session_id"]
    t2 = await _chat(client, headers, "yes", session_id=sid)
    assert t2.json()["pending_confirmation"] is None

    t3 = await _chat(client, headers, "yes", session_id=sid)
    tools = [t["tool"] for t in t3.json()["tool_calls"]]
    assert "place_order" not in tools
