"""Order preview, placement, tracking, cancellation."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.eta import haversine_km, order_eta_minutes
from app.commerce.pricing import EXTRA_CONFIRM_THRESHOLD, compute_breakdown
from app.commerce.restaurant_service import (
    CITY_CENTERS,
    CommerceError,
    NotFound,
)
from app.commerce.safety import is_restaurant_open_now, validate_dish_for_profile
from app.commerce.simulator import can_transition, compute_expected_status
from app.core.config import settings
from app.models import (
    Address,
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderEvent,
    OrderItem,
    Restaurant,
    UserProfile,
)
from app.security.auth import new_id, utcnow_naive


def _ttl_minutes() -> int:
    return getattr(settings, "order_confirmation_ttl_minutes", 15)


def _snapshot_hash(items: list[tuple[str, int, int]]) -> str:
    canonical = ";".join(
        f"{did}:{qty}:{price}" for did, qty, price in sorted(items)
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


async def _resolve_user_location(
    session: AsyncSession,
    user_id: str,
    profile_city: str,
    address_id: str | None,
) -> tuple[float, float]:
    if address_id:
        addr = await session.get(Address, address_id)
        if addr and addr.user_id == user_id and addr.lat and addr.lng:
            return addr.lat, addr.lng

    default = await session.scalar(
        select(Address).where(
            Address.user_id == user_id, Address.is_default == True
        )
    )
    if default and default.lat and default.lng:
        return default.lat, default.lng

    any_addr = await session.scalar(
        select(Address).where(
            Address.user_id == user_id, Address.lat.isnot(None)
        )
    )
    if any_addr and any_addr.lat and any_addr.lng:
        return any_addr.lat, any_addr.lng

    return CITY_CENTERS.get(profile_city, CITY_CENTERS["Bengaluru"])


async def preview_order(
    session: AsyncSession,
    user_id: str,
    profile: UserProfile,
    address_id: str | None = None,
) -> dict:
    cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
    if cart is None:
        raise CommerceError("cart is empty")

    items = (
        await session.scalars(
            select(CartItem).where(CartItem.cart_id == cart.id)
        )
    ).all()
    if not items:
        raise CommerceError("cart is empty")
    if cart.restaurant_id is None:
        raise CommerceError("cart has no restaurant")

    restaurant = await session.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("restaurant not found")
    if not is_restaurant_open_now(restaurant):
        raise CommerceError("restaurant is currently closed")

    dish_map: dict[str, Dish] = {}
    for item in items:
        dish = await session.get(Dish, item.dish_id)
        if dish is None:
            raise CommerceError(f"dish {item.dish_id} not found")
        safety = validate_dish_for_profile(dish, profile)
        if not safety.allowed:
            raise CommerceError(f"item {item.dish_id}: {safety.reason}")
        dish_map[item.dish_id] = dish

    user_lat, user_lng = await _resolve_user_location(
        session, user_id, profile.city, address_id
    )
    distance_km = haversine_km(user_lat, user_lng, restaurant.lat, restaurant.lng)

    price_items = [(dish_map[i.dish_id].price, i.quantity) for i in items]
    breakdown = compute_breakdown(price_items, distance_km)

    if profile.budget and breakdown.total > profile.budget:
        raise CommerceError(
            f"Order total \u20b9{breakdown.total} exceeds your budget \u20b9{profile.budget}."
        )

    max_prep = max(dish_map[i.dish_id].prep_minutes for i in items)
    eta = order_eta_minutes(max_prep, distance_km)

    snapshot_pairs = [
        (i.dish_id, i.quantity, dish_map[i.dish_id].price) for i in items
    ]
    s_hash = _snapshot_hash(snapshot_pairs)

    confirmation = OrderConfirmation(
        id=new_id(),
        user_id=user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        snapshot_hash=s_hash,
        total_amount=breakdown.total,
        expires_at=utcnow_naive()
        + timedelta(minutes=_ttl_minutes()),
        requires_extra_confirm=breakdown.total >= EXTRA_CONFIRM_THRESHOLD,
    )
    session.add(confirmation)
    await session.commit()

    return {
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at.isoformat(),
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
        },
        "items": [
            {
                "dish_id": i.dish_id,
                "name": dish_map[i.dish_id].name,
                "quantity": i.quantity,
                "unit_price": dish_map[i.dish_id].price,
                "line_total": i.quantity * dish_map[i.dish_id].price,
            }
            for i in items
        ],
        "subtotal": breakdown.subtotal,
        "delivery_fee": breakdown.delivery_fee,
        "tax": breakdown.tax,
        "total": breakdown.total,
        "eta_minutes": eta,
        "requires_extra_confirm": breakdown.requires_extra_confirm,
    }


async def place_order(
    session: AsyncSession,
    user_id: str,
    profile: UserProfile,
    confirmation_id: str,
    extra_confirmed: bool = False,
    address_id: str | None = None,
) -> dict:
    conf = await session.get(OrderConfirmation, confirmation_id)
    if conf is None:
        raise CommerceError("confirmation not found")
    if conf.user_id != user_id:
        raise CommerceError("confirmation belongs to another user")
    if conf.consumed_at is not None:
        raise CommerceError("confirmation already used")
    if conf.expires_at <= utcnow_naive():
        raise CommerceError("confirmation expired")

    cart = await session.get(Cart, conf.cart_id)
    if cart is None:
        raise CommerceError("cart not found")
    if cart.user_id != user_id:
        raise CommerceError("cart belongs to another user")
    if cart.version != conf.cart_version:
        raise CommerceError("cart changed since preview; generate a new preview")

    items = (
        await session.scalars(
            select(CartItem).where(CartItem.cart_id == cart.id)
        )
    ).all()
    if not items:
        raise CommerceError("cart is empty")

    dish_map: dict[str, Dish] = {}
    for item in items:
        dish = await session.get(Dish, item.dish_id)
        if dish is None:
            raise CommerceError(f"dish {item.dish_id} not found")
        safety = validate_dish_for_profile(dish, profile)
        if not safety.allowed:
            raise CommerceError(f"item {item.dish_id}: {safety.reason}")
        dish_map[item.dish_id] = dish

    snapshot_pairs = [
        (i.dish_id, i.quantity, dish_map[i.dish_id].price) for i in items
    ]
    if _snapshot_hash(snapshot_pairs) != conf.snapshot_hash:
        raise CommerceError("cart contents changed; generate a new preview")

    restaurant = await session.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError("restaurant not found")
    if not is_restaurant_open_now(restaurant):
        raise CommerceError("restaurant is currently closed")

    user_lat, user_lng = await _resolve_user_location(
        session, user_id, profile.city, address_id
    )
    distance_km = haversine_km(user_lat, user_lng, restaurant.lat, restaurant.lng)

    price_items = [(dish_map[i.dish_id].price, i.quantity) for i in items]
    breakdown = compute_breakdown(price_items, distance_km)

    if profile.budget and breakdown.total > profile.budget:
        raise CommerceError(
            f"Order total \u20b9{breakdown.total} exceeds your budget \u20b9{profile.budget}."
        )

    if breakdown.total != conf.total_amount:
        raise CommerceError("total changed; generate a new preview")

    if conf.requires_extra_confirm and not extra_confirmed:
        raise CommerceError(
            f"total is {breakdown.total}; requires extra confirmation "
            f"(>= {EXTRA_CONFIRM_THRESHOLD})"
        )

    now = utcnow_naive()
    order = Order(
        id=new_id(),
        user_id=user_id,
        restaurant_id=restaurant.id,
        address_id=address_id,
        status="PLACED",
        subtotal=breakdown.subtotal,
        delivery_fee=breakdown.delivery_fee,
        tax=breakdown.tax,
        total=breakdown.total,
        eta_minutes=order_eta_minutes(
            max(dish_map[i.dish_id].prep_minutes for i in items),
            distance_km,
        ),
    )
    session.add(order)
    await session.flush()

    for item in items:
        dish = dish_map[item.dish_id]
        session.add(
            OrderItem(
                id=new_id(),
                order_id=order.id,
                dish_id=dish.id,
                name_snapshot=dish.name,
                veg_type_snapshot=dish.veg_type,
                jain_friendly_snapshot=dish.jain_friendly,
                allergens_snapshot=list(dish.allergens or []),
                quantity=item.quantity,
                unit_price=dish.price,
                line_total=dish.price * item.quantity,
            )
        )

    session.add(
        OrderEvent(
            id=new_id(),
            order_id=order.id,
            status="PLACED",
            note="order placed",
        )
    )

    conf.consumed_at = now

    for item in items:
        await session.delete(item)
    cart.restaurant_id = None
    cart.version += 1

    await session.commit()
    return await track_order(session, user_id, order.id)


async def track_order(
    session: AsyncSession, user_id: str, order_id: str
) -> dict:
    order = await session.get(Order, order_id)
    if order is None:
        raise NotFound("order not found")
    if order.user_id != user_id:
        raise NotFound("order not found")

    if getattr(settings, "order_simulator_mode", "on_track") == "on_track":
        expected = compute_expected_status(order)
        if expected != order.status and can_transition(
            order.status, expected
        ):
            order.status = expected
            session.add(
                OrderEvent(
                    id=new_id(),
                    order_id=order.id,
                    status=expected,
                    note="simulator",
                )
            )
            await session.commit()

    items = (
        await session.scalars(
            select(OrderItem).where(OrderItem.order_id == order.id)
        )
    ).all()
    events = (
        await session.scalars(
            select(OrderEvent)
            .where(OrderEvent.order_id == order.id)
            .order_by(OrderEvent.created_at)
        )
    ).all()

    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "tax": order.tax,
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "items": [
            {
                "dish_id": it.dish_id,
                "name": it.name_snapshot,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "line_total": it.line_total,
            }
            for it in items
        ],
        "events": [
            {
                "status": e.status,
                "note": e.note,
                "at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }


async def cancel_order(
    session: AsyncSession, user_id: str, order_id: str
) -> dict:
    order = await session.get(Order, order_id)
    if order is None:
        raise NotFound("order not found")
    if order.user_id != user_id:
        raise NotFound("order not found")
    if not can_transition(order.status, "CANCELLED"):
        raise CommerceError(f"cannot cancel from status {order.status}")

    order.status = "CANCELLED"
    session.add(
        OrderEvent(
            id=new_id(),
            order_id=order.id,
            status="CANCELLED",
            note="cancelled by user",
        )
    )
    await session.commit()
    return await track_order(session, user_id, order_id)
