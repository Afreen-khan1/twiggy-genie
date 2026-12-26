"""ETA calculation: prep time + travel time.

Formula:
    ETA = max(prep_minutes across cart items) + travel_minutes(distance)
    travel_minutes(km) = ceil(km * 3)

The multiplier 3 assumes ~20 km/h average speed in Indian cities with
traffic. Documented approximation, not real GPS tracking.

Fallback when no saved address has coordinates: 5 km default distance.
"""

from __future__ import annotations

import math

DEFAULT_DISTANCE_KM = 5.0
MINUTES_PER_KM = 3.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def travel_minutes(distance_km: float) -> int:
    if distance_km < 0:
        raise ValueError("distance_km must be >= 0")
    return max(1, math.ceil(distance_km * MINUTES_PER_KM))


def order_eta_minutes(max_prep_minutes: int, distance_km: float) -> int:
    return max_prep_minutes + travel_minutes(distance_km)
