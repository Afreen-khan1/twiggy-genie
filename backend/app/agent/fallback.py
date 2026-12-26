"""Deterministic rule-based planner — no LLM required."""

from __future__ import annotations

import math
import re

from app.agent.state import Plan, SessionState, ToolCall
from app.commerce.eta import haversine_km
from app.commerce.restaurant_service import CITY_CENTERS

CONFIRM_WORDS = {
    "yes", "y", "yeah", "yep", "confirm", "ok", "okay",
    "place", "place it", "place order", "order it",
    "go ahead", "do it", "sure", "proceed",
}
NEGATE_WORDS = {"no", "n", "nope", "cancel", "not now", "don't", "stop", "abort"}

_MULTI_TURN_RE = re.compile(
    r"^(make it|make that|add one more|one more|same again|another one|make\s+\d+|make it\s+\d+)\b",
    re.IGNORECASE,
)


def is_confirm(msg: str) -> bool:
    return msg.strip().lower() in CONFIRM_WORDS


def is_negate(msg: str) -> bool:
    return msg.strip().lower() in NEGATE_WORDS


def _is_ambiguous(msg: str) -> bool:
    words = [w for w in msg.strip().split() if w]
    return len(words) < 3


def _estimate_fee(profile_city: str, lat: float, lng: float) -> int:
    center = CITY_CENTERS.get(profile_city, CITY_CENTERS["Bengaluru"])
    dist = haversine_km(center[0], center[1], lat, lng)
    return min(80, math.ceil(30 + 5 * dist))


def _extract_constraints(msg: str) -> dict:
    out: dict = {}
    low = msg.lower()

    m = re.search(
        r"(?:under|below|max|budget|upto|up to|<=|<)\s*(?:rs\.?|inr|₹)?\s*(\d+)",
        low,
    )
    if m:
        out["budget"] = int(m.group(1))

    cuisines = [
        "biryani", "chinese", "south indian", "north indian",
        "street food", "seafood", "desserts", "healthy",
    ]
    for c in cuisines:
        if c in low:
            out["cuisine"] = c.title()
            break

    if "spicy" in low or "hot" in low:
        out["spicy"] = True
    return out


def plan_fallback(
    messages: list[dict],
    profile,
    state: SessionState,
    last_tool_name: str | None = None,
    last_tool_result: dict | None = None,
) -> Plan:
    last_user = ""
    for m in reversed(messages):
        if m["role"] == "user":
            last_user = m.get("content") or ""
            break

    if messages[-1]["role"] == "tool":
        return _next_after_tool(last_user, last_tool_name, last_tool_result, profile, state)

    msg = last_user.strip().lower()
    user_turns = sum(1 for m in messages if m.get("role") == "user")

    # First-turn multi-turn reference without context -> clarify
    if user_turns <= 1 and _MULTI_TURN_RE.match(msg):
        return Plan(
            tool_calls=[],
            message="What would you like two of? Tell me the dish or restaurant and I'll set it up.",
        )

    if is_confirm(msg):
        if state.pending_confirmation_id:
            return Plan(
                tool_calls=[
                    ToolCall(
                        "place_order",
                        {
                            "confirmation_id": state.pending_confirmation_id,
                            "extra_confirmed": state.pending_extra_confirm,
                        },
                    )
                ],
                message="",
            )
        return Plan(
            tool_calls=[],
            message="There's no pending order to confirm. What would you like to order?",
        )

    if is_negate(msg):
        return Plan(
            tool_calls=[],
            message="Okay, cart is unchanged. What would you like to change?",
        )

    if any(w in msg for w in ("track", "where is", "status", "when will", "delivery")):
        if state.pending_order_id:
            return Plan(
                tool_calls=[ToolCall("track_order", {"order_id": state.pending_order_id})],
                message="",
            )
        return Plan(
            tool_calls=[],
            message="I don't have a recent order to track. Please place an order first.",
        )

    if "cancel" in msg and state.pending_order_id:
        return Plan(
            tool_calls=[ToolCall("cancel_order", {"order_id": state.pending_order_id})],
            message="",
        )

    if "cart" in msg or "show me" in msg:
        return Plan(tool_calls=[ToolCall("view_cart", {})], message="")

    if _is_ambiguous(msg):
        return Plan(
            tool_calls=[],
            message=(
                "Could you tell me a bit more? For example, cuisine, budget, "
                "or whether you want something spicy?"
            ),
        )

    c = _extract_constraints(msg)
    search_args: dict = {"city": profile.city}
    if c.get("cuisine"):
        search_args["cuisine"] = c["cuisine"]
    if c.get("budget"):
        search_args["max_dish_price"] = c["budget"]

    state.desired_budget = c.get("budget")
    state.desired_spicy = bool(c.get("spicy"))

    return Plan(
        tool_calls=[ToolCall("search_restaurants", search_args)],
        message="",
    )


def _next_after_tool(
    last_user: str,
    tool_name: str | None,
    tool_result: dict | None,
    profile,
    state: SessionState,
) -> Plan:
    tr = tool_result or {}

    if isinstance(tr, dict) and tr.get("error"):
        return Plan(
            tool_calls=[],
            message=f"I couldn't complete that: {tr['error']}",
        )

    if tool_name == "search_restaurants":
        rest = tr.get("restaurants") or []
        if not rest:
            return Plan(
                tool_calls=[],
                message=(
                    "I couldn't find restaurants matching your preferences. "
                    "Try relaxing the budget or cuisine."
                ),
            )

        budget = state.desired_budget or profile.budget or None
        candidates = rest
        if budget:
            fitting = []
            for r in candidates:
                minp = r.get("min_safe_price")
                if minp is None:
                    continue
                fee = _estimate_fee(profile.city, r["lat"], r["lng"])
                allowed = (budget - fee) / 1.05
                if minp <= allowed:
                    fitting.append(r)
            if fitting:
                candidates = fitting
            else:
                return Plan(
                    tool_calls=[],
                    message=(
                        f"I couldn't find a restaurant with a dish that fits within "
                        f"₹{budget} including delivery and tax. Try a higher budget."
                    ),
                )

        top = max(candidates, key=lambda r: r.get("rating") or 0)
        state.chosen_restaurant = top["id"]
        state.chosen_restaurant_name = top["name"]
        state.chosen_restaurant_lat = top.get("lat")
        state.chosen_restaurant_lng = top.get("lng")
        return Plan(
            tool_calls=[ToolCall("get_menu", {"restaurant_id": top["id"]})],
            message="",
        )

    if tool_name == "get_menu":
        dishes: list[dict] = []
        for cat in tr.get("categories") or []:
            dishes.extend(cat.get("dishes") or [])
        if not dishes:
            return Plan(
                tool_calls=[],
                message="That restaurant has no dishes compatible with your profile.",
            )

        budget = state.desired_budget or profile.budget or None
        if budget:
            rest_info = tr.get("restaurant") or {}
            rlat = state.chosen_restaurant_lat if state.chosen_restaurant_lat is not None else rest_info.get("lat")
            rlng = state.chosen_restaurant_lng if state.chosen_restaurant_lng is not None else rest_info.get("lng")
            if rlat is not None and rlng is not None:
                fee = _estimate_fee(profile.city, rlat, rlng)
            else:
                fee = 80

            def _fits(d):
                p = d["price"]
                tax = math.ceil(0.05 * p)
                return p + fee + tax <= budget

            fitting = [d for d in dishes if _fits(d)]
            if fitting:
                dishes = fitting
            else:
                return Plan(
                    tool_calls=[],
                    message=(
                        f"No dish at this restaurant fits within ₹{budget} including "
                        f"delivery and tax. Try a higher budget or a different cuisine."
                    ),
                )

        if state.desired_spicy:
            spicy = [d for d in dishes if d.get("spice_level", 0) >= 3]
            if spicy:
                dishes = spicy

        dish = max(dishes, key=lambda d: d.get("rating") or 0)
        state.chosen_dish_id = dish["id"]
        state.chosen_dish_name = dish["name"]
        return Plan(
            tool_calls=[
                ToolCall("add_to_cart", {"dish_id": dish["id"], "quantity": 1})
            ],
            message="",
        )

    if tool_name == "add_to_cart":
        return Plan(tool_calls=[ToolCall("preview_order", {})], message="")

    if tool_name == "preview_order":
        state.pending_confirmation_id = tr.get("confirmation_id")
        state.pending_total = tr.get("total")
        state.pending_extra_confirm = bool(tr.get("requires_extra_confirm"))

        items = tr.get("items") or []
        desc = ", ".join(f"{i['quantity']}x {i['name']}" for i in items)
        rest = (tr.get("restaurant") or {}).get("name", "")
        reply = (
            f"I found {desc} from {rest}. "
            f"Subtotal ₹{tr.get('subtotal')}, delivery ₹{tr.get('delivery_fee')}, "
            f"tax ₹{tr.get('tax')}. Total ₹{tr.get('total')}. "
            f"ETA ~{tr.get('eta_minutes')} min. Shall I place the order? (yes/no)"
        )
        if state.pending_extra_confirm:
            reply += (
                " Since the total is ₹2000 or more, "
                "please confirm again with 'yes' to proceed."
            )
        return Plan(tool_calls=[], message=reply)

    if tool_name == "place_order":
        state.pending_confirmation_id = None
        state.pending_order_id = tr.get("order_id")
        return Plan(
            tool_calls=[],
            message=(
                f"Order placed! Order ID: {tr.get('order_id')}. "
                f"Status: {tr.get('status')}. ETA: {tr.get('eta_minutes')} minutes."
            ),
        )

    if tool_name == "track_order":
        return Plan(
            tool_calls=[],
            message=(
                f"Your order {tr.get('order_id')} is currently {tr.get('status')}. "
                f"ETA: {tr.get('eta_minutes')} minutes."
            ),
        )

    if tool_name == "cancel_order":
        return Plan(
            tool_calls=[],
            message=f"Order {tr.get('order_id')} has been {tr.get('status', '').lower()}.",
        )

    if tool_name == "view_cart":
        items = tr.get("items") or []
        if not items:
            return Plan(tool_calls=[], message="Your cart is empty.")
        desc = ", ".join(f"{i['quantity']}x {i['name']}" for i in items)
        return Plan(
            tool_calls=[],
            message=f"Your cart has {desc}. Total ₹{tr.get('total')}.",
        )

    return Plan(tool_calls=[], message="Done.")
