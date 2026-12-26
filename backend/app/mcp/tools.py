"""Tool handlers — the 8 MCP tools, calling shared commerce services."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce import cart_service, order_service, restaurant_service
from app.commerce.eta import haversine_km, order_eta_minutes
from app.commerce.pricing import PriceBreakdown, compute_breakdown
from app.commerce.restaurant_service import SearchFilters
from app.commerce.safety import validate_dish_for_profile
from app.db.session import AsyncSessionLocal
from app.mcp.auth import current_user_id
from app.models import Cart, CartItem, Dish, Restaurant, UserProfile


class ToolAuthError(Exception):
    pass


def _require_user_id() -> str:
    uid = current_user_id.get()
    if not uid:
        raise ToolAuthError("unauthenticated")
    return uid


async def _load_profile(session: AsyncSession, user_id: str) -> UserProfile:
    profile = await session.get(UserProfile, user_id)
    if profile is None:
        raise ToolAuthError("profile not found")
    return profile


def _zero_breakdown() -> PriceBreakdown:
    return PriceBreakdown(0, 0, 0, 0, False)


async def mcp_search_restaurants(
    city=None, cuisine=None, veg_only=False, jain_only=False,
    max_eta_minutes=None, max_dish_price=None, min_rating=None,
    open_now=None, price_band=None,
) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        profile = await _load_profile(session, user_id)
        user_lat, user_lng = await order_service._resolve_user_location(
            session, user_id, profile.city, None
        )
        filters = SearchFilters(
            city=city, cuisine=cuisine, veg_only=veg_only,
            jain_only=jain_only, max_eta_minutes=max_eta_minutes,
            min_rating=min_rating, open_now=open_now,
            price_band=price_band, user_lat=user_lat, user_lng=user_lng,
        )
        results = await restaurant_service.search_restaurants(
            session, profile, filters
        )

        if max_dish_price is not None:
            filtered = []
            for r in results:
                dishes = (await session.scalars(
                    select(Dish).where(
                        Dish.restaurant_id == r["id"],
                        Dish.is_available == True,
                    )
                )).all()
                if any(
                    d.price <= max_dish_price
                    and validate_dish_for_profile(d, profile).allowed
                    for d in dishes
                ):
                    filtered.append(r)
            results = filtered

        return {
            "restaurants": results,
            "count": len(results),
        }


async def mcp_get_menu(restaurant_id: str) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        profile = await _load_profile(session, user_id)
        return await restaurant_service.get_menu(session, profile, restaurant_id)


async def mcp_add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        profile = await _load_profile(session, user_id)
        item = await cart_service.add_item(
            session, user_id, profile, dish_id, quantity
        )
        dish = await session.get(Dish, item.dish_id)
        return {
            "added": {
                "item_id": item.id,
                "dish_id": item.dish_id,
                "name": dish.name if dish else "",
                "quantity": item.quantity,
            }
        }


async def mcp_view_cart() -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        profile = await _load_profile(session, user_id)
        cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
        if cart is None:
            return {
                "cart_id": None, "restaurant_id": None,
                "restaurant_name": None, "version": 0, "items": [],
                "subtotal": 0, "delivery_fee": 0, "tax": 0, "total": 0,
                "eta_minutes": None,
            }
        items = (await session.scalars(
            select(CartItem).where(CartItem.cart_id == cart.id)
        )).all()
        if not items:
            return {
                "cart_id": cart.id, "restaurant_id": None,
                "restaurant_name": None, "version": cart.version,
                "items": [], "subtotal": 0, "delivery_fee": 0, "tax": 0,
                "total": 0, "eta_minutes": None,
            }

        dish_map: dict[str, Dish] = {}
        for it in items:
            d = await session.get(Dish, it.dish_id)
            if d is not None:
                dish_map[it.dish_id] = d

        restaurant = (await session.get(Restaurant, cart.restaurant_id)
                      if cart.restaurant_id else None)
        user_lat, user_lng = await order_service._resolve_user_location(
            session, user_id, profile.city, None
        )
        distance_km = (haversine_km(user_lat, user_lng, restaurant.lat, restaurant.lng)
                       if restaurant else 5.0)
        price_items = [
            (dish_map[i.dish_id].price, i.quantity)
            for i in items if i.dish_id in dish_map
        ]
        breakdown = compute_breakdown(price_items, distance_km)
        max_prep = max(
            (dish_map[i.dish_id].prep_minutes
             for i in items if i.dish_id in dish_map),
            default=0,
        )
        eta = order_eta_minutes(max_prep, distance_km) if max_prep > 0 else None

        return {
            "cart_id": cart.id,
            "restaurant_id": cart.restaurant_id,
            "restaurant_name": restaurant.name if restaurant else None,
            "version": cart.version,
            "items": [
                {
                    "item_id": it.id,
                    "dish_id": it.dish_id,
                    "name": dish_map[it.dish_id].name,
                    "quantity": it.quantity,
                    "unit_price": dish_map[it.dish_id].price,
                    "line_total": dish_map[it.dish_id].price * it.quantity,
                    "veg_type": dish_map[it.dish_id].veg_type,
                    "jain_friendly": dish_map[it.dish_id].jain_friendly,
                    "allergens": list(dish_map[it.dish_id].allergens or []),
                }
                for it in items if it.dish_id in dish_map
            ],
            "subtotal": breakdown.subtotal,
            "delivery_fee": breakdown.delivery_fee,
            "tax": breakdown.tax,
            "total": breakdown.total,
            "eta_minutes": eta,
        }


async def mcp_preview_order(address_id=None) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        profile = await _load_profile(session, user_id)
        return await order_service.preview_order(
            session, user_id, profile, address_id=address_id
        )


async def mcp_place_order(confirmation_id: str,
                          extra_confirmed: bool = False,
                          address_id=None) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        profile = await _load_profile(session, user_id)
        return await order_service.place_order(
            session, user_id, profile,
            confirmation_id=confirmation_id,
            extra_confirmed=extra_confirmed,
            address_id=address_id,
        )


async def mcp_track_order(order_id: str) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        return await order_service.track_order(session, user_id, order_id)


async def mcp_cancel_order(order_id: str) -> dict:
    user_id = _require_user_id()
    async with AsyncSessionLocal() as session:
        return await order_service.cancel_order(session, user_id, order_id)
