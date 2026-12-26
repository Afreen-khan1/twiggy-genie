"""Restaurant search and menu retrieval with safety filtering."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commerce.eta import haversine_km, order_eta_minutes
from app.commerce.safety import is_restaurant_open_now, validate_dish_for_profile
from app.models import Dish, Restaurant, UserProfile


class CommerceError(Exception):
    pass


class NotFound(CommerceError):
    pass


CITY_CENTERS = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


@dataclass
class SearchFilters:
    city: str | None = None
    cuisine: str | None = None
    price_band: int | None = None
    min_rating: float | None = None
    open_now: bool | None = None
    veg_only: bool = False
    jain_only: bool = False
    max_eta_minutes: int | None = None
    user_lat: float | None = None
    user_lng: float | None = None


async def search_restaurants(
    session: AsyncSession,
    profile: UserProfile,
    filters: SearchFilters,
) -> list[dict]:
    stmt = select(Restaurant)
    if filters.city:
        stmt = stmt.where(Restaurant.city == filters.city)
    if filters.cuisine:
        stmt = stmt.where(Restaurant.cuisine == filters.cuisine)
    if filters.price_band is not None:
        stmt = stmt.where(Restaurant.price_band == filters.price_band)
    if filters.min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= filters.min_rating)

    restaurants = (await session.scalars(stmt)).all()
    results: list[dict] = []

    for r in restaurants:
        is_open = is_restaurant_open_now(r)
        if filters.open_now is not None and is_open != filters.open_now:
            continue

        dishes = (
            await session.scalars(
                select(Dish).where(
                    Dish.restaurant_id == r.id, Dish.is_available == True
                )
            )
        ).all()

        safe_dishes = [
            d for d in dishes if validate_dish_for_profile(d, profile).allowed
        ]
        if filters.veg_only:
            safe_dishes = [d for d in safe_dishes if d.veg_type == "veg"]
        if filters.jain_only:
            safe_dishes = [
                d
                for d in safe_dishes
                if d.veg_type == "veg" and d.jain_friendly
            ]

        if not safe_dishes:
            continue

        if (
            filters.max_eta_minutes is not None
            and filters.user_lat is not None
            and filters.user_lng is not None
        ):
            dist = haversine_km(
                filters.user_lat, filters.user_lng, r.lat, r.lng
            )
            min_prep = min(d.prep_minutes for d in safe_dishes)
            eta = order_eta_minutes(min_prep, dist)
            if eta > filters.max_eta_minutes:
                continue

        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "rating": r.rating,
                "price_band": r.price_band,
                "is_open_now": is_open,
                "lat": r.lat,
                "lng": r.lng,
                "safe_dish_count": len(safe_dishes),
                "min_safe_price": min(d.price for d in safe_dishes),
            }
        )

    return results


def _dish_dict(d: Dish) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "price": d.price,
        "veg_type": d.veg_type,
        "jain_friendly": d.jain_friendly,
        "spice_level": d.spice_level,
        "allergens": list(d.allergens or []),
        "allergen_data_source": d.allergen_data_source,
        "prep_minutes": d.prep_minutes,
        "rating": d.rating,
        "category": d.category,
        "is_available": d.is_available,
    }


async def get_menu(
    session: AsyncSession,
    profile: UserProfile,
    restaurant_id: str,
    include_unsafe: bool = False,
) -> dict:
    restaurant = await session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFound(f"restaurant {restaurant_id} not found")

    dishes = (
        await session.scalars(
            select(Dish)
            .where(Dish.restaurant_id == restaurant_id)
            .order_by(Dish.category, Dish.name)
        )
    ).all()

    safe: list[Dish] = []
    for d in dishes:
        if include_unsafe or validate_dish_for_profile(d, profile).allowed:
            safe.append(d)

    categories: dict[str, list[dict]] = {}
    for d in safe:
        categories.setdefault(d.category, []).append(_dish_dict(d))

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "rating": restaurant.rating,
            "price_band": restaurant.price_band,
            "is_open_now": is_restaurant_open_now(restaurant),
            "lat": restaurant.lat,
            "lng": restaurant.lng,
        },
        "categories": [
            {"name": cat, "dishes": items}
            for cat, items in sorted(categories.items())
        ],
    }
