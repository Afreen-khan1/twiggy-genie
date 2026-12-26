"""Cart operations. Every mutation validates safety and bumps Cart.version."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.restaurant_service import CommerceError, NotFound
from app.commerce.safety import validate_dish_for_profile
from app.models import Cart, CartItem, Dish, UserProfile
from app.security.auth import new_id


class SafetyViolation(CommerceError):
    pass


class Conflict(CommerceError):
    pass


async def get_or_create_cart(session: AsyncSession, user_id: str) -> Cart:
    cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
    if cart is None:
        cart = Cart(id=new_id(), user_id=user_id, version=0)
        session.add(cart)
        await session.flush()
    return cart


async def add_item(
    session: AsyncSession,
    user_id: str,
    profile: UserProfile,
    dish_id: str,
    quantity: int = 1,
) -> CartItem:
    if quantity < 1:
        raise CommerceError("quantity must be >= 1")

    dish = await session.get(Dish, dish_id)
    if dish is None:
        raise NotFound(f"dish {dish_id} not found")

    safety = validate_dish_for_profile(dish, profile)
    if not safety.allowed:
        raise SafetyViolation(safety.reason)

    cart = await get_or_create_cart(session, user_id)

    if cart.restaurant_id is not None and cart.restaurant_id != dish.restaurant_id:
        raise Conflict(
            f"cart contains items from {cart.restaurant_id}; "
            f"clear cart before adding from {dish.restaurant_id}"
        )

    if cart.restaurant_id is None:
        cart.restaurant_id = dish.restaurant_id

    existing = await session.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id, CartItem.dish_id == dish_id
        )
    )
    if existing is not None:
        existing.quantity += quantity
        item = existing
    else:
        item = CartItem(
            id=new_id(),
            cart_id=cart.id,
            dish_id=dish_id,
            quantity=quantity,
        )
        session.add(item)

    cart.version += 1
    await session.commit()
    await session.refresh(item)
    return item


async def update_quantity(
    session: AsyncSession,
    user_id: str,
    cart_item_id: str,
    quantity: int,
) -> CartItem | None:
    if quantity < 0:
        raise CommerceError("quantity must be >= 0")

    item = await session.scalar(
        select(CartItem)
        .join(Cart, Cart.id == CartItem.cart_id)
        .where(CartItem.id == cart_item_id, Cart.user_id == user_id)
    )
    if item is None:
        raise NotFound("cart item not found")

    cart = await session.get(Cart, item.cart_id)

    if quantity == 0:
        await session.delete(item)
        if cart is not None:
            cart.version += 1
        await session.commit()
        return None

    item.quantity = quantity
    if cart is not None:
        cart.version += 1
    await session.commit()
    await session.refresh(item)
    return item


async def remove_item(
    session: AsyncSession, user_id: str, cart_item_id: str
) -> None:
    await update_quantity(session, user_id, cart_item_id, 0)


async def clear_cart(session: AsyncSession, user_id: str) -> None:
    cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
    if cart is None:
        return
    items = (
        await session.scalars(
            select(CartItem).where(CartItem.cart_id == cart.id)
        )
    ).all()
    for item in items:
        await session.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    await session.commit()
