"""Order lifecycle simulator — deterministic, time-based.

States: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
CANCELLED is a terminal state reachable from PLACED or ACCEPTED.
"""

from __future__ import annotations

from datetime import datetime, timezone

LIFECYCLE = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
THRESHOLDS = {
    "PLACED": 0.0,
    "ACCEPTED": 0.10,
    "PREPARING": 0.35,
    "OUT_FOR_DELIVERY": 0.75,
    "DELIVERED": 1.0,
}


def _as_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_expected_status(order, now: datetime | None = None) -> str:
    if order.status in ("DELIVERED", "CANCELLED"):
        return order.status
    if now is None:
        now = datetime.now(timezone.utc)
    now = _as_aware(now)
    placed = _as_aware(order.placed_at)
    elapsed = (now - placed).total_seconds()
    eta_seconds = max(1, order.eta_minutes * 60)
    fraction = elapsed / eta_seconds
    expected = "PLACED"
    for state in LIFECYCLE:
        if fraction >= THRESHOLDS[state]:
            expected = state
        else:
            break
    return expected


def can_transition(current: str, target: str) -> bool:
    if current == target:
        return True
    if current in ("DELIVERED", "CANCELLED"):
        return False
    if target == "CANCELLED":
        return current in ("PLACED", "ACCEPTED")
    try:
        ci = LIFECYCLE.index(current)
        ti = LIFECYCLE.index(target)
    except ValueError:
        return False
    return ti == ci + 1
