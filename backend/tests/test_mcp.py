"""MCP tool tests — exercise the 8 tools directly (in-process).

The tools are called as Python coroutines (not through HTTP). This tests
the same logic path that FastMCP wraps for transport. HTTP-level behavior
(Streamable HTTP, bearer auth, 8 tool schemas) is verified separately via
MCP Inspector and curl.

Coverage:
  * unauthenticated tool call -> ToolAuthError
  * search_restaurants: city filter, veg_only
  * get_menu: unsafe dishes filtered out
  * add_to_cart: happy, diet rejection, allergen rejection, jain rejection
  * view_cart: empty, after add
  * preview_order: empty cart fails, creates confirmation
  * place_order: happy, missing confirmation, replay, expired, wrong user,
                 cart changed, extra_confirm above 2000
  * track_order: happy, cross-user 404
  * cancel_order: happy, delivered fails
  * cross-user cart isolation
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db.base import Base
from app.models import (
    Order,
    OrderConfirmation,
    Restaurant,
    User,
    UserProfile,
)
from scripts.ingest import SOURCE_DIR, ingest_all


# ---------------------------------------------------------------------------
# Seeded DB (module-scoped) + per-test engine & monkeypatch
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def seeded_db_url(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mcp")
    db_url = f"sqlite+aiosqlite:///{tmp}/mcp.db"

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
            await session.execute(
                update(Restaurant).values(
                    opens_at=datetime(2000, 1, 1, 0, 0).time(),
                    closes_at=datetime(2000, 1, 1, 23, 59).time(),
                )
            )
            await session.commit()
        await engine.dispose()

    asyncio.run(_setup())
    return db_url


@pytest_asyncio.fixture
async def mcp_env(seeded_db_url, monkeypatch):
    """Function-scoped: fresh engine, patch AsyncSessionLocal in mcp modules."""
    engine = create_async_engine(seeded_db_url)
    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    import app.mcp.auth as mcp_auth
    import app.mcp.tools as mcp_tools

    monkeypatch.setattr(mcp_auth, "AsyncSessionLocal", factory)
    monkeypatch.setattr(mcp_tools, "AsyncSessionLocal", factory)

    yield factory
    await engine.dispose()


@pytest_asyncio.fixture
async def mcp_user(mcp_env):
    """Factory that creates a fresh user and switches the ContextVar to them."""
    from app.mcp.auth import current_user_id
    from app.security.auth import hash_password, new_id

    async def _make(
        diet: str = "veg",
        allergens: list[str] | None = None,
        city: str = "Bengaluru",
        budget: int = 1000,
    ) -> str:
        uid = new_id()
        async with mcp_env() as session:
            session.add(
                User(
                    id=uid,
                    email=f"mcp-{uid}@test.local",
                    password_hash=hash_password("x"),
                    is_eval=True,
                )
            )
            session.add(
                UserProfile(
                    user_id=uid,
                    diet=diet,
                    allergens=allergens or [],
                    city=city,
                    budget=budget,
                    preferred_cuisines=[],
                    spice_preference=3,
                )
            )
            await session.commit()
        current_user_id.set(uid)
        return uid

    yield _make
    # Do NOT call reset(token): pytest-asyncio may run teardown in a
    # different async Context than the test body, and ContextVar.reset()
    # rejects tokens from another Context. Setting None is safe.
    current_user_id.set(None)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


async def test_unauthenticated_tool_raises(mcp_env):
    from app.mcp import tools as t

    with pytest.raises(t.ToolAuthError):
        await t.mcp_search_restaurants()
    with pytest.raises(t.ToolAuthError):
        await t.mcp_view_cart()


# ---------------------------------------------------------------------------
# search_restaurants
# ---------------------------------------------------------------------------


async def test_search_restaurants_city(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="nonveg")
    result = await t.mcp_search_restaurants(city="Bengaluru")
    assert result["count"] == 20
    assert all(r["city"] == "Bengaluru" for r in result["restaurants"])


async def test_search_veg_only_filter(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="nonveg")
    all_res = await t.mcp_search_restaurants(city="Bengaluru")
    veg_res = await t.mcp_search_restaurants(city="Bengaluru", veg_only=True)
    assert veg_res["count"] <= all_res["count"]
    assert veg_res["count"] > 0


# ---------------------------------------------------------------------------
# get_menu
# ---------------------------------------------------------------------------


async def test_get_menu_filters_unsafe(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    menu = await t.mcp_get_menu("R001")
    dish_ids = [d["id"] for cat in menu["categories"] for d in cat["dishes"]]
    assert "D0002" not in dish_ids  # nonveg hidden
    assert "D0001" in dish_ids


# ---------------------------------------------------------------------------
# add_to_cart
# ---------------------------------------------------------------------------


async def test_add_to_cart_happy(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    result = await t.mcp_add_to_cart("D0001", 1)
    assert result["added"]["dish_id"] == "D0001"
    assert result["added"]["quantity"] == 1


async def test_add_to_cart_rejects_diet_violation(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    with pytest.raises(Exception) as exc_info:
        await t.mcp_add_to_cart("D0002", 1)  # nonveg
    assert "diet" in str(exc_info.value).lower()


async def test_add_to_cart_rejects_allergen(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg", allergens=["peanut"])
    with pytest.raises(Exception) as exc_info:
        await t.mcp_add_to_cart("D0010", 1)  # has peanut
    assert "allergen" in str(exc_info.value).lower()


async def test_add_to_cart_rejects_jain(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="jain", allergens=[])
    with pytest.raises(Exception) as exc_info:
        await t.mcp_add_to_cart("D0001", 1)  # veg but not jain-friendly
    assert "diet" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# view_cart
# ---------------------------------------------------------------------------


async def test_view_cart_empty(mcp_user):
    from app.mcp import tools as t

    await mcp_user()
    cart = await t.mcp_view_cart()
    assert cart["items"] == []
    assert cart["total"] == 0


async def test_view_cart_after_add(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    cart = await t.mcp_view_cart()
    assert len(cart["items"]) == 1
    assert cart["items"][0]["dish_id"] == "D0001"
    assert cart["subtotal"] == 343
    assert cart["total"] == cart["subtotal"] + cart["delivery_fee"] + cart["tax"]


# ---------------------------------------------------------------------------
# preview_order
# ---------------------------------------------------------------------------


async def test_preview_empty_cart_fails(mcp_user):
    from app.mcp import tools as t

    await mcp_user()
    with pytest.raises(Exception) as exc_info:
        await t.mcp_preview_order()
    assert "empty" in str(exc_info.value).lower()


async def test_preview_creates_confirmation(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    assert "confirmation_id" in preview
    assert preview["subtotal"] == 343
    assert preview["requires_extra_confirm"] is False


# ---------------------------------------------------------------------------
# place_order
# ---------------------------------------------------------------------------


async def test_place_order_happy(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    order = await t.mcp_place_order(preview["confirmation_id"])
    assert order["status"] == "PLACED"
    assert order["total"] == preview["total"]


async def test_place_order_missing_confirmation(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    with pytest.raises(Exception):
        await t.mcp_place_order("nonexistent-id")


async def test_place_order_replay(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    await t.mcp_place_order(preview["confirmation_id"])
    with pytest.raises(Exception) as exc_info:
        await t.mcp_place_order(preview["confirmation_id"])
    msg = str(exc_info.value).lower()
    assert "used" in msg or "already" in msg


async def test_place_order_expired(mcp_user, mcp_env):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()

    async with mcp_env() as session:
        await session.execute(
            update(OrderConfirmation)
            .where(OrderConfirmation.id == preview["confirmation_id"])
            .values(
                expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
                - timedelta(minutes=10)
            )
        )
        await session.commit()

    with pytest.raises(Exception) as exc_info:
        await t.mcp_place_order(preview["confirmation_id"])
    assert "expired" in str(exc_info.value).lower()


async def test_place_order_wrong_user(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()

    # Switch to a second user
    await mcp_user(diet="veg")

    with pytest.raises(Exception) as exc_info:
        await t.mcp_place_order(preview["confirmation_id"])
    assert "another user" in str(exc_info.value).lower()


async def test_place_order_cart_changed(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    await t.mcp_add_to_cart("D0001", 1)  # modify cart after preview

    with pytest.raises(Exception) as exc_info:
        await t.mcp_place_order(preview["confirmation_id"])
    assert "changed" in str(exc_info.value).lower()


async def test_place_order_extra_confirm_required(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg", budget=5000)
    await t.mcp_add_to_cart("D0001", 6)  # 6 x 343 = 2058 + fee + tax >= 2000
    preview = await t.mcp_preview_order()
    assert preview["requires_extra_confirm"] is True

    with pytest.raises(Exception) as exc_info:
        await t.mcp_place_order(
            preview["confirmation_id"], extra_confirmed=False
        )
    msg = str(exc_info.value).lower()
    assert "extra confirmation" in msg or "requires" in msg

    order = await t.mcp_place_order(
        preview["confirmation_id"], extra_confirmed=True
    )
    assert order["status"] == "PLACED"


# ---------------------------------------------------------------------------
# track_order
# ---------------------------------------------------------------------------


async def test_track_order_happy(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    order = await t.mcp_place_order(preview["confirmation_id"])

    tracked = await t.mcp_track_order(order["order_id"])
    assert tracked["order_id"] == order["order_id"]
    assert tracked["status"] in (
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    )


async def test_track_order_wrong_user(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    order = await t.mcp_place_order(preview["confirmation_id"])

    await mcp_user(diet="veg")

    with pytest.raises(Exception):
        await t.mcp_track_order(order["order_id"])


# ---------------------------------------------------------------------------
# cancel_order
# ---------------------------------------------------------------------------


async def test_cancel_order_happy(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    order = await t.mcp_place_order(preview["confirmation_id"])

    cancelled = await t.mcp_cancel_order(order["order_id"])
    assert cancelled["status"] == "CANCELLED"


async def test_cancel_delivered_fails(mcp_user, mcp_env):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)
    preview = await t.mcp_preview_order()
    order = await t.mcp_place_order(preview["confirmation_id"])

    async with mcp_env() as session:
        await session.execute(
            update(Order)
            .where(Order.id == order["order_id"])
            .values(status="DELIVERED")
        )
        await session.commit()

    with pytest.raises(Exception) as exc_info:
        await t.mcp_cancel_order(order["order_id"])
    msg = str(exc_info.value).lower()
    assert "cannot cancel" in msg or "status" in msg


# ---------------------------------------------------------------------------
# Cross-user isolation
# ---------------------------------------------------------------------------


async def test_cross_user_cart_isolation(mcp_user):
    from app.mcp import tools as t

    await mcp_user(diet="veg")
    await t.mcp_add_to_cart("D0001", 1)

    await mcp_user(diet="veg")
    cart = await t.mcp_view_cart()
    assert cart["items"] == []
