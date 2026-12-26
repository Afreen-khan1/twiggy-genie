"""State and plan dataclasses shared by planner and orchestrator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ToolCall:
    name: str
    args: dict = field(default_factory=dict)


@dataclass
class Plan:
    tool_calls: list[ToolCall] = field(default_factory=list)
    message: str = ""


@dataclass
class SessionState:
    # durable — persisted to DB between turns
    pending_confirmation_id: str | None = None
    pending_total: int | None = None
    pending_extra_confirm: bool = False
    pending_order_id: str | None = None

    # ephemeral — lives only within a single turn's tool loop
    desired_budget: int | None = None
    desired_spicy: bool = False
    chosen_restaurant: str | None = None
    chosen_restaurant_name: str | None = None
    chosen_restaurant_lat: float | None = None
    chosen_restaurant_lng: float | None = None
    chosen_dish_id: str | None = None
    chosen_dish_name: str | None = None
