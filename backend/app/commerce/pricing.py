"""Deterministic order pricing. All amounts are integer rupees."""

from __future__ import annotations

import math
from dataclasses import dataclass

DELIVERY_BASE = 30
DELIVERY_PER_KM = 5
DELIVERY_CAP = 80
TAX_RATE = 0.05
EXTRA_CONFIRM_THRESHOLD = 2000


@dataclass(frozen=True)
class PriceBreakdown:
    subtotal: int
    delivery_fee: int
    tax: int
    total: int
    requires_extra_confirm: bool


def compute_subtotal(items: list[tuple[int, int]]) -> int:
    return sum(p * q for p, q in items)


def compute_delivery_fee(distance_km: float) -> int:
    raw = DELIVERY_BASE + DELIVERY_PER_KM * distance_km
    return min(DELIVERY_CAP, int(math.ceil(raw)))


def compute_tax(subtotal: int) -> int:
    return int(math.ceil(subtotal * TAX_RATE))


def compute_breakdown(
    items: list[tuple[int, int]],
    distance_km: float,
) -> PriceBreakdown:
    subtotal = compute_subtotal(items)
    fee = compute_delivery_fee(distance_km)
    tax = compute_tax(subtotal)
    total = subtotal + fee + tax
    return PriceBreakdown(
        subtotal=subtotal,
        delivery_fee=fee,
        tax=tax,
        total=total,
        requires_extra_confirm=total >= EXTRA_CONFIRM_THRESHOLD,
    )
