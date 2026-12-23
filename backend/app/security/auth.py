"""Password hashing, bearer-token generation, and the FastAPI auth dependency.

Design:
  - Passwords: Argon2id via pwdlib (PasswordHash.recommended()).
  - Bearer tokens: 256-bit random strings (secrets.token_urlsafe(32)).
    Only the SHA-256 hash is stored in `sessions.token_hash`. If the database
    leaks, raw tokens cannot be recovered.
  - The raw token is never stored, logged, or returned in any response
    other than the one that created it (signup/login/eval-token).
  - TTL: settings.session_ttl_hours (default 24h). Expiry is stored naive UTC.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException, status
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models import AuthSession, User, UserProfile

_password_hash = PasswordHash.recommended()


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


def hash_password(plain: str) -> str:
    return _password_hash.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _password_hash.verify(plain, hashed)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Token primitives
# ---------------------------------------------------------------------------


def new_id() -> str:
    return str(uuid.uuid4())


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def utcnow_naive() -> datetime:
    """Naive UTC now. All token-expiry comparisons use this format."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def session_expiry() -> datetime:
    return utcnow_naive() + timedelta(hours=settings.session_ttl_hours)


# ---------------------------------------------------------------------------
# Auth dependency
# ---------------------------------------------------------------------------


@dataclass
class AuthContext:
    user: User
    profile: UserProfile
    session: AuthSession


async def get_auth_context(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw = authorization.split(" ", 1)[1].strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty bearer token",
        )

    token_hash = hash_token(raw)
    stmt = select(AuthSession).where(
        AuthSession.token_hash == token_hash,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > utcnow_naive(),
    )
    session = await db.scalar(stmt)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or revoked token",
        )

    user = await db.get(User, session.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    profile = await db.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Profile missing for user",
        )

    return AuthContext(user=user, profile=profile, session=session)