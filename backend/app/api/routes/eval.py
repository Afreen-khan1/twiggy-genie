from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.allergen_aliases import normalize_user_allergen_list
from app.db.session import get_db
from app.models import AuthSession, User, UserProfile
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.security.auth import (
    generate_token,
    hash_password,
    hash_token,
    new_id,
    session_expiry,
)

router = APIRouter(prefix="/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse)
async def create_eval_token(
    body: EvalTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> EvalTokenResponse:
    """Mandatory competition contract endpoint.

    Creates a fresh isolated user with the requested profile and returns a
    bearer token. Every call creates a new user — two calls with the same
    body return two different tokens that authenticate as two different users.

    The email is synthesised as `eval-<uuid>@eval.twiggy.local` so it cannot
    collide with real signups. The password is a random token nobody knows;
    eval users cannot log in with `/api/auth/login`.
    """
    user_id = new_id()
    email = f"eval-{user_id}@eval.twiggy.local"
    random_pw = generate_token()  # never exposed, never usable

    user = User(
        id=user_id,
        email=email,
        password_hash=hash_password(random_pw),
        is_eval=True,
    )
    profile = UserProfile(
        user_id=user_id,
        diet=body.diet,
        allergens=normalize_user_allergen_list(body.allergens),
        city=body.city.strip(),
        budget=body.budget,
    )

    raw_token = generate_token()
    session = AuthSession(
        id=new_id(),
        token_hash=hash_token(raw_token),
        user_id=user_id,
        expires_at=session_expiry(),
    )

    db.add(user)
    await db.flush()
    db.add(profile)
    db.add(session)
    await db.commit()

    return EvalTokenResponse(token=raw_token)