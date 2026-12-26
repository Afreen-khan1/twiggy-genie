"""Bearer-token auth for the MCP endpoint."""
from __future__ import annotations

import json
from contextvars import ContextVar

from sqlalchemy import select

from app.db.session import AsyncSessionLocal
from app.models import AuthSession
from app.security.auth import hash_token, utcnow_naive

current_user_id: ContextVar[str | None] = ContextVar(
    "current_mcp_user_id", default=None
)


async def validate_bearer_to_user_id(raw_token: str) -> str | None:
    if not raw_token:
        return None
    token_hash = hash_token(raw_token)
    async with AsyncSessionLocal() as session:
        sess = await session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_hash,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > utcnow_naive(),
            )
        )
        return sess.user_id if sess is not None else None


async def _send_json(send, status: int, payload: dict) -> None:
    body = json.dumps(payload).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class MCPAuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Because MCP is mounted at "/", only enforce auth for /mcp paths.
        if not scope.get("path", "").startswith("/mcp"):
            await self.app(scope, receive, send)
            return

        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        authorization = headers.get("authorization", "")

        if not authorization.lower().startswith("bearer "):
            await _send_json(
                send, 401, {"error": "missing or malformed Authorization header"}
            )
            return

        raw_token = authorization.split(" ", 1)[1].strip()
        if not raw_token:
            await _send_json(send, 401, {"error": "empty bearer token"})
            return

        user_id = await validate_bearer_to_user_id(raw_token)
        if user_id is None:
            await _send_json(
                send, 401, {"error": "invalid, expired, or revoked token"}
            )
            return

        token_ctx = current_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_user_id.reset(token_ctx)
