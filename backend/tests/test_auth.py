"""Auth, profile, address, and eval-token endpoint tests."""

from __future__ import annotations

from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest_asyncio.fixture
async def client(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/test.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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


async def _signup(client, email: str = "a@example.com", password: str = "password123"):
    r = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": password},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_signup_returns_token(client):
    data = await _signup(client)
    assert "token" in data
    assert "user_id" in data
    assert data["email"] == "a@example.com"


async def test_signup_duplicate_email(client):
    await _signup(client)
    r = await client.post(
        "/api/auth/signup",
        json={"email": "a@example.com", "password": "password123"},
    )
    assert r.status_code == 409


async def test_signup_short_password(client):
    r = await client.post(
        "/api/auth/signup",
        json={"email": "b@example.com", "password": "short"},
    )
    assert r.status_code == 422


async def test_login_success(client):
    await _signup(client)
    r = await client.post(
        "/api/auth/login",
        json={"email": "a@example.com", "password": "password123"},
    )
    assert r.status_code == 200
    assert "token" in r.json()


async def test_login_wrong_password(client):
    await _signup(client)
    r = await client.post(
        "/api/auth/login",
        json={"email": "a@example.com", "password": "wrongpass1"},
    )
    assert r.status_code == 401


async def test_login_unknown_email(client):
    r = await client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "password123"},
    )
    assert r.status_code == 401


async def test_logout_revokes_token(client):
    data = await _signup(client)
    token = data["token"]
    headers = {"Authorization": f"Bearer {token}"}

    r = await client.get("/api/me", headers=headers)
    assert r.status_code == 200

    r = await client.post("/api/auth/logout", headers=headers)
    assert r.status_code == 200

    r = await client.get("/api/me", headers=headers)
    assert r.status_code == 401


async def test_get_me_without_token(client):
    r = await client.get("/api/me")
    assert r.status_code == 401


async def test_get_me_invalid_token(client):
    r = await client.get("/api/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401


async def test_get_me_returns_profile(client):
    data = await _signup(client)
    r = await client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert r.status_code == 200
    profile = r.json()
    assert profile["email"] == "a@example.com"
    assert profile["diet"] == "veg"
    assert profile["allergens"] == []
    assert profile["budget"] == 500


async def test_patch_me_updates_profile(client):
    data = await _signup(client)
    r = await client.patch(
        "/api/me",
        json={"diet": "jain", "budget": 800, "city": "Mumbai"},
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert r.status_code == 200
    p = r.json()
    assert p["diet"] == "jain"
    assert p["budget"] == 800
    assert p["city"] == "Mumbai"


async def test_patch_me_unknown_diet_rejected(client):
    data = await _signup(client)
    r = await client.patch(
        "/api/me",
        json={"diet": "non-veg"},
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert r.status_code == 422


async def test_patch_me_allergen_alias_normalized(client):
    data = await _signup(client)
    r = await client.patch(
        "/api/me",
        json={"allergens": ["peanuts", "Tree-Nut"]},
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert r.status_code == 200
    assert r.json()["allergens"] == ["peanut", "tree_nut"]


async def test_two_users_cannot_read_each_other(client):
    a = await _signup(client, email="a@example.com")
    b = await _signup(client, email="b@example.com")

    ra = await client.get(
        "/api/me", headers={"Authorization": f"Bearer {a['token']}"}
    )
    rb = await client.get(
        "/api/me", headers={"Authorization": f"Bearer {b['token']}"}
    )
    assert ra.json()["user_id"] == a["user_id"]
    assert rb.json()["user_id"] == b["user_id"]
    assert ra.json()["user_id"] != rb.json()["user_id"]


async def test_patch_me_only_touches_own_profile(client):
    a = await _signup(client, email="a@example.com")
    b = await _signup(client, email="b@example.com")

    await client.patch(
        "/api/me",
        json={"budget": 9999},
        headers={"Authorization": f"Bearer {a['token']}"},
    )

    rb = await client.get(
        "/api/me", headers={"Authorization": f"Bearer {b['token']}"}
    )
    assert rb.json()["budget"] == 500


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_eval_token_accepts_all_diets(client, diet):
    r = await client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": [], "city": "Bengaluru", "budget": 500},
    )
    assert r.status_code == 200
    data = r.json()
    assert "token" in data
    assert isinstance(data["token"], str)
    assert len(data["token"]) > 20

    me = await client.get(
        "/api/me", headers={"Authorization": f"Bearer {data['token']}"}
    )
    assert me.status_code == 200
    assert me.json()["diet"] == diet


async def test_eval_token_rejects_unknown_diet(client):
    r = await client.post(
        "/api/eval/token",
        json={"diet": "vegan", "allergens": [], "city": "Bengaluru", "budget": 500},
    )
    assert r.status_code == 422


async def test_eval_token_rejects_missing_fields(client):
    r = await client.post("/api/eval/token", json={"diet": "veg"})
    assert r.status_code == 422


async def test_eval_token_normalizes_allergen_aliases(client):
    r = await client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanuts", "Tree Nuts"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert r.status_code == 200
    token = r.json()["token"]
    me = await client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["allergens"] == ["peanut", "tree_nut"]


async def test_eval_token_creates_fresh_users(client):
    body = {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500}
    r1 = await client.post("/api/eval/token", json=body)
    r2 = await client.post("/api/eval/token", json=body)
    t1 = r1.json()["token"]
    t2 = r2.json()["token"]
    assert t1 != t2

    me1 = await client.get("/api/me", headers={"Authorization": f"Bearer {t1}"})
    me2 = await client.get("/api/me", headers={"Authorization": f"Bearer {t2}"})
    assert me1.json()["user_id"] != me2.json()["user_id"]


async def test_eval_token_response_is_exactly_token(client):
    r = await client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    )
    assert r.status_code == 200
    assert list(r.json().keys()) == ["token"]


async def test_address_crud(client):
    data = await _signup(client)
    headers = {"Authorization": f"Bearer {data['token']}"}

    r = await client.post(
        "/api/me/addresses",
        json={
            "label": "Home",
            "line1": "123 Main St",
            "city": "Bengaluru",
            "is_default": True,
        },
        headers=headers,
    )
    assert r.status_code == 201
    addr_id = r.json()["id"]

    r = await client.get("/api/me/addresses", headers=headers)
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["id"] == addr_id

    r = await client.patch(
        f"/api/me/addresses/{addr_id}",
        json={"label": "Work"},
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["label"] == "Work"

    r = await client.delete(f"/api/me/addresses/{addr_id}", headers=headers)
    assert r.status_code == 204

    r = await client.get("/api/me/addresses", headers=headers)
    assert r.json() == []


async def test_address_cross_user_isolation(client):
    a = await _signup(client, email="a@example.com")
    b = await _signup(client, email="b@example.com")
    headers_a = {"Authorization": f"Bearer {a['token']}"}
    headers_b = {"Authorization": f"Bearer {b['token']}"}

    r = await client.post(
        "/api/me/addresses",
        json={"label": "Home", "line1": "A's house", "city": "Bengaluru"},
        headers=headers_a,
    )
    addr_id = r.json()["id"]

    r = await client.patch(
        f"/api/me/addresses/{addr_id}",
        json={"label": "hacked"},
        headers=headers_b,
    )
    assert r.status_code == 404

    r = await client.delete(f"/api/me/addresses/{addr_id}", headers=headers_b)
    assert r.status_code == 404

    r = await client.get("/api/me/addresses", headers=headers_a)
    assert r.json()[0]["label"] == "Home"