"""Backend safety checks — the only code path that decides dish safety.

Every cart mutation and every order preview/placement calls these. The LLM
cannot bypass them because they are not in a prompt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

from app.commerce.diet import is_dish_allowed_for_diet
from app.models import Dish, Restaurant, UserProfile

# IST without needing tzdata (Windows-friendly)
IST = timezone(timedelta(hours=5, minutes=30))


@dataclass(frozen=True)
class SafetyResult:
    allowed: bool
    reason: str = ""


def validate_dish_for_profile(dish: Dish, profile: UserProfile) -> SafetyResult:
    if not dish.is_available:
        return SafetyResult(False, "dish is not available")

    if not is_dish_allowed_for_diet(profile.diet, dish.veg_type, dish.jain_friendly):
        return SafetyResult(
            False,
            f"diet mismatch: user={profile.diet}, dish={dish.veg_type}, "
            f"jain_friendly={dish.jain_friendly}",
        )

    user_allergens = set(profile.allergens or [])
    dish_allergens = set(dish.allergens or [])
    overlap = user_allergens & dish_allergens
    if overlap:
        return SafetyResult(False, f"allergen conflict: {sorted(overlap)}")

    return SafetyResult(True, "")


def is_restaurant_open_now(restaurant: Restaurant, now: datetime | None = None) -> bool:
    if not restaurant.is_open_flag:
        return False
    if now is None:
        now = datetime.now(IST)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    else:
        now = now.astimezone(IST)
    current = now.time()
    return restaurant.opens_at <= current < restaurant.closes_at
