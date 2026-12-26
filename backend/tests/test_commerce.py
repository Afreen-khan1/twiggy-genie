"""Commerce API tests: search, menu, cart, safety, confirmation, orders."""

from __future__ import annotations

import asyncio
from datetime import time

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Restaurant
from scripts.ingest import SOURCE_DIR, ingest_all


# ---------------------------------------------------------------------------
# Module-scoped seeded DB
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def seeded_db_url(tmp_path_factory):
    """Seed a fresh SQLite DB once for all tests in this module.

    Sync fixture that uses asyncio.run to set up the DB file. That avoids
    any pytest-asyncio loop-scope mismatch between the fixture and tests.
    """
    tmp = tmp_path_factory.mktemp("commerce")
    db_url = f"sqlite+aiosqlite:///{tmp}/commerce.db"

    async def _setup() -> None:
        engine = create_async_engine(db_url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session_factory = async_sessionmaker(
            engine, class_=AsyncSession, expire_on_commit=False
        )
        async with session_factory() as session:
            await ingest_all(session, SOURCE_DIR)
        # Make all restaurants always-open so tests are not wall-clock dependent
        async with session_factory() as session:
            await session.execute(
                update(Restaurant).values(
                    opens_at=time(0, 0, 0), closes_at=time(23, 59, 59)
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(_setup())
    return db_url


@pytest_asyncio.fixture
async def client(seeded_db_url):
    engine = create_async_engine(seeded_db_url)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_get_db():
        async with session_factory() as session:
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


async def _add_to_cart(client, headers, dish_id: str, quantity: int = 1):
    return await client.post(
        "/api/cart/items",
        json={"dish_id": dish_id, "quantity": quantity},
        headers=headers,
    )


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


async def test_search_returns_all_restaurants(client):
    headers = await _make_user(client, diet="nonveg")
    r = await client.get("/api/restaurants", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) == 120


async def test_search_city_filter(client):
    headers = await _make_user(client, diet="nonveg")
    r = await client.get("/api/restaurants?city=Mumbai", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 20
    assert all(x["city"] == "Mumbai" for x in data)


async def test_search_cuisine_filter(client):
    headers = await _make_user(client, diet="nonveg")
    r = await client.get("/api/restaurants?cuisine=Biryani", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data) > 0
    assert all(x["cuisine"] == "Biryani" for x in data)


async def test_search_veg_only(client):
    headers = await _make_user(client, diet="nonveg")
    r = await client.get("/api/restaurants?veg_only=true", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) > 0


async def test_search_jain_only(client):
    headers = await _make_user(client, diet="nonveg")
    r = await client.get("/api/restaurants?jain_only=true", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) > 0


async def test_search_requires_auth(client):
    r = await client.get("/api/restaurants")
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------


async def test_menu_returns_dishes(client):
    headers = await _make_user(client, diet="nonveg")
    r = await client.get("/api/restaurants/R001/menu", headers=headers)
    assert r.status_code == 200
    data = r.json()
    dish_ids = [d["id"] for cat in data["categories"] for d in cat["dishes"]]
    assert len(dish_ids) == 25
    assert "D0002" in dish_ids  # nonveg user sees nonveg


async def test_menu_filters_unsafe_dishes(client):
    headers = await _make_user(client, diet="veg")
    r = await client.get("/api/restaurants/R001/menu", headers=headers)
    assert r.status_code == 200
    data = r.json()
    dish_ids = [d["id"] for cat in data["categories"] for d in cat["dishes"]]
    assert "D0002" not in dish_ids  # nonveg dish hidden from veg user
    assert "D0001" in dish_ids


async def test_menu_unknown_restaurant_404(client):
    headers = await _make_user(client)
    r = await client.get("/api/restaurants/R999/menu", headers=headers)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


async def test_cart_add_item(client):
    headers = await _make_user(client, diet="veg")
    r = await _add_to_cart(client, headers, "D0001", 1)
    assert r.status_code == 201
    data = r.json()
    assert len(data["items"]) == 1
    assert data["items"][0]["dish_id"] == "D0001"
    assert data["restaurant_id"] == "R001"


async def test_cart_add_same_dish_increments(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    r = await _add_to_cart(client, headers, "D0001", 1)
    assert r.status_code == 201
    assert r.json()["items"][0]["quantity"] == 2


async def test_cart_add_different_restaurant_conflict(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)  # R001
    r = await _add_to_cart(client, headers, "D0051", 1)  # R003
    assert r.status_code == 409


async def test_cart_update_quantity(client):
    headers = await _make_user(client, diet="veg")
    r = await _add_to_cart(client, headers, "D0001", 1)
    item_id = r.json()["items"][0]["item_id"]
    r = await client.patch(
        f"/api/cart/items/{item_id}",
        json={"quantity": 3},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["items"][0]["quantity"] == 3


async def test_cart_remove_item(client):
    headers = await _make_user(client, diet="veg")
    r = await _add_to_cart(client, headers, "D0001", 1)
    item_id = r.json()["items"][0]["item_id"]
    r = await client.delete(f"/api/cart/items/{item_id}", headers=headers)
    assert r.status_code == 204
    r = await client.get("/api/cart", headers=headers)
    assert r.json()["items"] == []


async def test_cart_clear(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    r = await client.post("/api/cart/clear", headers=headers)
    assert r.status_code == 204
    r = await client.get("/api/cart", headers=headers)
    assert r.json()["items"] == []


# ---------------------------------------------------------------------------
# Safety enforcement
# ---------------------------------------------------------------------------


async def test_cart_rejects_nonveg_for_veg_user(client):
    headers = await _make_user(client, diet="veg")
    r = await _add_to_cart(client, headers, "D0002", 1)  # nonveg
    assert r.status_code == 400
    assert "diet" in r.json()["detail"].lower()


async def test_cart_rejects_allergen_conflict(client):
    headers = await _make_user(client, allergens=["peanut"])
    r = await _add_to_cart(client, headers, "D0010", 1)  # has peanut
    assert r.status_code == 400
    assert "allergen" in r.json()["detail"].lower()


async def test_cart_rejects_non_jain_veg_for_jain_user(client):
    headers = await _make_user(client, diet="jain")
    r = await _add_to_cart(client, headers, "D0001", 1)  # veg but not jain-friendly
    assert r.status_code == 400


async def test_cart_accepts_jain_friendly_for_jain_user(client):
    headers = await _make_user(client, diet="jain", allergens=[])
    r = await _add_to_cart(client, headers, "D0003", 1)  # veg, jain-friendly
    assert r.status_code == 201


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------


async def test_preview_empty_cart_fails(client):
    headers = await _make_user(client)
    r = await client.post("/api/orders/preview", json={}, headers=headers)
    assert r.status_code == 400


async def test_preview_returns_confirmation(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    r = await client.post("/api/orders/preview", json={}, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert "confirmation_id" in data
    assert data["subtotal"] == 343
    assert (
        data["total"]
        == data["subtotal"] + data["delivery_fee"] + data["tax"]
    )
    assert 30 <= data["delivery_fee"] <= 80
    assert data["tax"] > 0
    assert data["eta_minutes"] > 0
    assert data["requires_extra_confirm"] is False


async def test_preview_closed_restaurant_fails(client, monkeypatch):
    from app.commerce import order_service

    monkeypatch.setattr(
        order_service, "is_restaurant_open_now", lambda r: False
    )
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    r = await client.post("/api/orders/preview", json={}, headers=headers)
    assert r.status_code == 400
    assert "closed" in r.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Place order
# ---------------------------------------------------------------------------


async def test_place_order_happy_path(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    conf_id = preview.json()["confirmation_id"]

    r = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id},
        headers=headers,
    )
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "PLACED"
    assert data["total"] == preview.json()["total"]
    assert len(data["items"]) == 1
    assert any(e["status"] == "PLACED" for e in data["events"])


async def test_place_order_invalid_confirmation(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    r = await client.post(
        "/api/orders",
        json={"confirmation_id": "does-not-exist"},
        headers=headers,
    )
    assert r.status_code == 400


async def test_place_order_expired_confirmation(client, monkeypatch):
    from app.commerce import order_service

    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)

    # Force confirmation to be created in the past
    monkeypatch.setattr(order_service, "_ttl_minutes", lambda: -5)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    conf_id = preview.json()["confirmation_id"]

    r = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id},
        headers=headers,
    )
    assert r.status_code == 400
    assert "expired" in r.json()["detail"].lower()


async def test_place_order_confirmation_replay(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    conf_id = preview.json()["confirmation_id"]

    r1 = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id},
        headers=headers,
    )
    assert r1.status_code == 201

    r2 = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id},
        headers=headers,
    )
    assert r2.status_code == 400
    assert "already used" in r2.json()["detail"].lower()


async def test_place_order_wrong_user_confirmation(client):
    headers_a = await _make_user(client, diet="veg")
    headers_b = await _make_user(client, diet="veg")

    await _add_to_cart(client, headers_a, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers_a
    )
    conf_id = preview.json()["confirmation_id"]

    r = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id},
        headers=headers_b,
    )
    assert r.status_code == 400
    assert "another user" in r.json()["detail"].lower()


async def test_place_order_cart_changed_after_preview(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    conf_id = preview.json()["confirmation_id"]

    # Modify cart after preview
    await _add_to_cart(client, headers, "D0001", 1)

    r = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id},
        headers=headers,
    )
    assert r.status_code == 400
    assert "changed" in r.json()["detail"].lower()


async def test_place_order_extra_confirm_required(client):
    headers = await _make_user(client, diet="veg", budget=5000)
    await _add_to_cart(client, headers, "D0001", 6)  # subtotal 2058 + fee + tax ≥ 2000

    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    data = preview.json()
    assert data["requires_extra_confirm"] is True
    assert data["total"] >= 2000
    conf_id = data["confirmation_id"]

    # Without extra_confirmed → 400
    r = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "extra_confirmed": False},
        headers=headers,
    )
    assert r.status_code == 400

    # With extra_confirmed → 201
    r = await client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "extra_confirmed": True},
        headers=headers,
    )
    assert r.status_code == 201


# ---------------------------------------------------------------------------
# Track + cancel
# ---------------------------------------------------------------------------


async def test_track_order_happy_path(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    place = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
        headers=headers,
    )
    order_id = place.json()["order_id"]

    r = await client.get(f"/api/orders/{order_id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["order_id"] == order_id
    assert r.json()["status"] in (
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    )


async def test_cancel_order_placed(client):
    headers = await _make_user(client, diet="veg")
    await _add_to_cart(client, headers, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers
    )
    place = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
        headers=headers,
    )
    order_id = place.json()["order_id"]

    r = await client.post(
        f"/api/orders/{order_id}/cancel", headers=headers
    )
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"


async def test_track_unknown_order_404(client):
    headers = await _make_user(client, diet="veg")
    r = await client.get("/api/orders/does-not-exist", headers=headers)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Cross-user isolation
# ---------------------------------------------------------------------------


async def test_cross_user_cart_isolation(client):
    headers_a = await _make_user(client, diet="veg")
    headers_b = await _make_user(client, diet="veg")

    await _add_to_cart(client, headers_a, "D0001", 1)

    r = await client.get("/api/cart", headers=headers_b)
    assert r.status_code == 200
    assert r.json()["items"] == []


async def test_cross_user_order_isolation(client):
    headers_a = await _make_user(client, diet="veg")
    headers_b = await _make_user(client, diet="veg")

    await _add_to_cart(client, headers_a, "D0001", 1)
    preview = await client.post(
        "/api/orders/preview", json={}, headers=headers_a
    )
    place = await client.post(
        "/api/orders",
        json={"confirmation_id": preview.json()["confirmation_id"]},
        headers=headers_a,
    )
    order_id = place.json()["order_id"]

    r = await client.get(f"/api/orders/{order_id}", headers=headers_b)
    assert r.status_code == 404
