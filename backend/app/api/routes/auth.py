from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.allergen_aliases import normalize_user_allergen_list
from app.db.session import get_db
from app.models import AuthSession, User, UserProfile
from app.schemas.auth import AuthResponse, LoginRequest, SignupRequest
from app.security.auth import (
    AuthContext,
    generate_token,
    get_auth_context,
    hash_password,
    hash_token,
    new_id,
    session_expiry,
    utcnow_naive,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _create_session(user_id: str) -> tuple[str, AuthSession]:
    raw = generate_token()
    sess = AuthSession(
        id=new_id(),
        token_hash=hash_token(raw),
        user_id=user_id,
        expires_at=session_expiry(),
    )
    return raw, sess


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    body: SignupRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    email = body.email.strip().lower()

    existing = await db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    user_id = new_id()
    user = User(
        id=user_id,
        email=email,
        password_hash=hash_password(body.password),
        is_eval=False,
    )
    profile = UserProfile(
        user_id=user_id,
        diet=body.diet,
        allergens=normalize_user_allergen_list(body.allergens),
        city=body.city.strip(),
        budget=body.budget,
    )
    raw, sess = _create_session(user_id)

    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    db.add(profile)
    db.add(sess)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")

    return AuthResponse(token=raw, user_id=user_id, email=email)


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    email = body.email.strip().lower()
    user = await db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    raw, sess = _create_session(user.id)
    db.add(sess)
    await db.commit()

    return AuthResponse(token=raw, user_id=user.id, email=user.email)


@router.post("/logout")
async def logout(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    ctx.session.revoked_at = utcnow_naive()
    await db.commit()
    return {"status": "logged out"}