from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.allergen_aliases import normalize_user_allergen_list
from app.db.session import get_db
from app.models import Address
from app.schemas.auth import (
    AddressCreate,
    AddressResponse,
    AddressUpdate,
    ProfileResponse,
    ProfileUpdateRequest,
)
from app.security.auth import AuthContext, get_auth_context, new_id

router = APIRouter(prefix="/me", tags=["profile"])


def _profile_to_response(ctx: AuthContext) -> ProfileResponse:
    return ProfileResponse(
        user_id=ctx.user.id,
        email=ctx.user.email,
        diet=ctx.profile.diet,  # type: ignore[arg-type]
        allergens=list(ctx.profile.allergens),
        city=ctx.profile.city,
        budget=ctx.profile.budget,
        preferred_cuisines=list(ctx.profile.preferred_cuisines),
        spice_preference=ctx.profile.spice_preference,
    )


@router.get("", response_model=ProfileResponse)
async def get_profile(ctx: AuthContext = Depends(get_auth_context)) -> ProfileResponse:
    return _profile_to_response(ctx)


@router.patch("", response_model=ProfileResponse)
async def update_profile(
    body: ProfileUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ProfileResponse:
    p = ctx.profile

    if body.diet is not None:
        p.diet = body.diet
    if body.allergens is not None:
        p.allergens = normalize_user_allergen_list(body.allergens)
    if body.city is not None:
        p.city = body.city.strip()
    if body.budget is not None:
        p.budget = body.budget
    if body.preferred_cuisines is not None:
        p.preferred_cuisines = [c.strip() for c in body.preferred_cuisines if c.strip()]
    if body.spice_preference is not None:
        p.spice_preference = body.spice_preference

    await db.commit()
    await db.refresh(p)
    return _profile_to_response(ctx)


# ---------------------------------------------------------------------------
# Addresses
# ---------------------------------------------------------------------------


def _address_to_response(a: Address) -> AddressResponse:
    return AddressResponse(
        id=a.id,
        label=a.label,
        line1=a.line1,
        line2=a.line2,
        city=a.city,
        lat=a.lat,
        lng=a.lng,
        is_default=a.is_default,
    )


async def _get_owned_address(
    address_id: str, user_id: str, db: AsyncSession
) -> Address:
    addr = await db.scalar(
        select(Address).where(Address.id == address_id, Address.user_id == user_id)
    )
    if addr is None:
        raise HTTPException(status_code=404, detail="Address not found")
    return addr


async def _clear_other_defaults(
    user_id: str, keep_id: str, db: AsyncSession
) -> None:
    await db.execute(
        update(Address)
        .where(Address.user_id == user_id, Address.id != keep_id)
        .values(is_default=False)
    )


@router.get("/addresses", response_model=list[AddressResponse])
async def list_addresses(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> list[AddressResponse]:
    rows = (
        await db.scalars(
            select(Address).where(Address.user_id == ctx.user.id).order_by(Address.created_at)
        )
    ).all()
    return [_address_to_response(a) for a in rows]


@router.post(
    "/addresses", response_model=AddressResponse, status_code=status.HTTP_201_CREATED
)
async def create_address(
    body: AddressCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AddressResponse:
    addr = Address(
        id=new_id(),
        user_id=ctx.user.id,
        label=body.label,
        line1=body.line1,
        line2=body.line2,
        city=body.city,
        lat=body.lat,
        lng=body.lng,
        is_default=body.is_default,
    )
    db.add(addr)
    await db.flush()
    if body.is_default:
        await _clear_other_defaults(ctx.user.id, addr.id, db)
    await db.commit()
    await db.refresh(addr)
    return _address_to_response(addr)


@router.patch("/addresses/{address_id}", response_model=AddressResponse)
async def update_address(
    address_id: str,
    body: AddressUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AddressResponse:
    addr = await _get_owned_address(address_id, ctx.user.id, db)

    for field in ("label", "line1", "line2", "city", "lat", "lng"):
        val = getattr(body, field)
        if val is not None:
            setattr(addr, field, val)
    if body.is_default is not None:
        addr.is_default = body.is_default
        if body.is_default:
            await _clear_other_defaults(ctx.user.id, addr.id, db)

    await db.commit()
    await db.refresh(addr)
    return _address_to_response(addr)


@router.delete("/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_address(
    address_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    addr = await _get_owned_address(address_id, ctx.user.id, db)
    await db.delete(addr)
    await db.commit()