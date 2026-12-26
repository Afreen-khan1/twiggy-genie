"""Deterministic rule-based planner — no LLM required.

Reads the message history (user turns + tool results) and returns the next
step. Re-invoked after each tool call until it returns an empty tool_calls
list — at which point its `message` is the final reply.

Covers:
  * ordering from natural language ("spicy veg under 300, no peanuts")
  * explicit confirmation gate ("yes" → place_order)
  * track / cancel / view cart
  * ambiguity → one clarifying question
"""

from __future__ import annotations

import re

from app.agent.state import Plan, SessionState, ToolCall

CONFIRM_WORDS = {
    "yes", "y", "yeah", "yep", "confirm", "ok", "okay",
    "place", "place it", "place order", "order it",
    "go ahead", "do it", "sure", "proceed",
}
NEGATE_WORDS = {"no", "n", "nope", "cancel", "not now", "don't", "stop", "abort"}


def is_confirm(msg: str) -> bool:
    return msg.strip().lower() in CONFIRM_WORDS


def is_negate(msg: str) -> bool:
    return msg.strip().lower() in NEGATE_WORDS


def _is_ambiguous(msg: str) -> bool:
    words = [w for w in msg.strip().split() if w]
    return len(words) < 3


def _extract_constraints(msg: str) -> dict:
    out: dict = {}
    low = msg.lower()

    # Budget: "under 300", "below ₹300", "budget 500", "max 200"
    m = re.search(
        r"(?:under|below|max|budget|upto|up to|<=|<)\s*(?:rs\.?|inr|₹)?\s*(\d+)",
        low,
    )
    if m:
        out["budget"] = int(m.group(1))

    # Cuisine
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
    """Decide the next step."""
    last_user = ""
    for m in reversed(messages):
        if m["role"] == "user":
            last_user = m.get("content") or ""
            break

    if messages[-1]["role"] == "tool":
        return _next_after_tool(last_user, last_tool_name, last_tool_result, profile, state)

    msg = last_user.strip().lower()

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
        top = max(rest, key=lambda r: r.get("rating") or 0)
        state.chosen_restaurant = top["id"]
        state.chosen_restaurant_name = top["name"]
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

        if state.desired_budget:
            within = [d for d in dishes if d["price"] <= state.desired_budget]
            if within:
                dishes = within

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
            f"Subtotal \u20b9{tr.get('subtotal')}, delivery \u20b9{tr.get('delivery_fee')}, "
            f"tax \u20b9{tr.get('tax')}. Total \u20b9{tr.get('total')}. "
            f"ETA ~{tr.get('eta_minutes')} min. Shall I place the order? (yes/no)"
        )
        if state.pending_extra_confirm:
            reply += (
                " Since the total is \u20b92000 or more, "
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
            message=f"Your cart has {desc}. Total \u20b9{tr.get('total')}.",
        )

    return Plan(tool_calls=[], message="Done.")
