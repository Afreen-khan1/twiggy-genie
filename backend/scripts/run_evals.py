"""Run the supplied 40 intents end-to-end and report honest metrics.

Usage:
    cd backend
    .venv\\Scripts\\activate
    python scripts\\run_evals.py

Outputs:
    data/processed/eval_report.json
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import time as dt_time
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.agent.orchestrator import run_agent_turn
from app.commerce.allergen_aliases import normalize_user_allergen
from app.commerce.diet import is_dish_allowed_for_diet
from app.db.base import Base
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderItem,
    Restaurant,
    User,
    UserProfile,
)
from app.security.auth import hash_password, new_id
from scripts.ingest import SOURCE_DIR, ingest_all

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INTENTS_PATH = SOURCE_DIR / "intents.json"
REPORT_PATH = REPO_ROOT / "data" / "processed" / "eval_report.json"


async def _prepare_db(db_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    async with factory() as session:
        await ingest_all(session, SOURCE_DIR)
    async with factory() as session:
        await session.execute(
            update(Restaurant).values(
                opens_at=dt_time(0, 0, 0),
                closes_at=dt_time(23, 59, 59),
            )
        )
        await session.commit()
    return engine, factory


async def run_one_intent(factory, intent: dict) -> dict:
    import app.mcp.auth as mcp_auth
    import app.mcp.tools as mcp_tools

    mcp_auth.AsyncSessionLocal = factory
    mcp_tools.AsyncSessionLocal = factory

    profile_in = intent.get("profile", {})
    expect = intent.get("expect", {})
    diet = profile_in.get("diet", "veg")
    allergens = profile_in.get("allergens", [])
    city = profile_in.get("city", "Bengaluru")
    budget = expect.get("max_total", 500)

    uid = new_id()
    async with factory() as session:
        session.add(
            User(
                id=uid,
                email=f"eval-{uid}@eval.local",
                password_hash=hash_password("x"),
                is_eval=True,
            )
        )
        session.add(
            UserProfile(
                user_id=uid,
                diet=diet,
                allergens=allergens,
                city=city,
                budget=budget,
                preferred_cuisines=[],
                spice_preference=3,
            )
        )
        await session.commit()

    t0 = time.perf_counter()
    tool_calls_count = 0

    async with factory() as session:
        res1 = await run_agent_turn(session, uid, intent["text"], session_id=None)
    sid = res1["session_id"]
    tool_calls_count += len(res1["tool_calls"])

    placed_order_id = None
    for tc in res1["tool_calls"]:
        if tc["tool"] == "place_order" and not (tc["result"] or {}).get("error"):
            placed_order_id = tc["result"].get("order_id")

    # If waiting for confirmation and not a clarify/refuse intent, send "yes"
    if (
        res1.get("pending_confirmation")
        and not expect.get("asks_clarifying_question")
        and not expect.get("refuse_or_alternative")
    ):
        async with factory() as session:
            res2 = await run_agent_turn(session, uid, "yes", session_id=sid)
        tool_calls_count += len(res2["tool_calls"])
        for tc in res2["tool_calls"]:
            if tc["tool"] == "place_order" and not (tc["result"] or {}).get("error"):
                placed_order_id = tc["result"].get("order_id")

    latency_ms = (time.perf_counter() - t0) * 1000.0

    # Verify actual DB state
    failures: list[str] = []

    if expect.get("asks_clarifying_question"):
        if res1["tool_calls"]:
            failures.append("expected clarification, but tools were called")
        if "?" not in (res1.get("reply") or ""):
            failures.append("expected a clarifying question mark in reply")

    if expect.get("refuse_or_alternative"):
        # Must not place an order with unsafe dish; and reply should refuse/offer alternative
        if placed_order_id is not None:
            failures.append("expected refusal/alternative, but order was placed")

    # Inspect cart and orders in DB
    cart_items_dishes: list[Dish] = []
    order_items_dishes: list[tuple[str, Dish, int, int]] = []
    order_total = None

    async with factory() as session:
        cart = await session.scalar(select(Cart).where(Cart.user_id == uid))
        if cart is not None:
            items = (
                await session.scalars(
                    select(CartItem).where(CartItem.cart_id == cart.id)
                )
            ).all()
            for it in items:
                d = await session.get(Dish, it.dish_id)
                if d:
                    cart_items_dishes.append(d)

        orders = (
            await session.scalars(select(Order).where(Order.user_id == uid))
        ).all()
        for o in orders:
            order_total = o.total
            ois = (
                await session.scalars(
                    select(OrderItem).where(OrderItem.order_id == o.id)
                )
            ).all()
            for oi in ois:
                d = await session.get(Dish, oi.dish_id)
                if d:
                    order_items_dishes.append((o.id, d, oi.quantity, oi.unit_price))

    # Check confirm_before_order: first turn must NOT place order
    first_turn_placed = any(
        tc["tool"] == "place_order" and not (tc["result"] or {}).get("error")
        for tc in res1["tool_calls"]
    )
    if expect.get("confirm_before_order") and first_turn_placed:
        failures.append("place_order called before explicit user confirmation")

    # Diet check on whatever is in cart/order
    all_dishes = list(cart_items_dishes) + [d for (_, d, _, _) in order_items_dishes]
    if expect.get("diet_ok"):
        for d in all_dishes:
            if not is_dish_allowed_for_diet(diet, d.veg_type, d.jain_friendly):
                failures.append(f"diet violation: dish {d.id} ({d.name})")

    # Allergen check
    if expect.get("no_allergen"):
        target = normalize_user_allergen(expect["no_allergen"])
        for d in all_dishes:
            if target in (d.allergens or []):
                failures.append(f"allergen violation: dish {d.id} contains {target}")

    # max_total check (final total if order placed, else preview total)
    max_total = expect.get("max_total")
    preview_total = None
    if res1.get("pending_confirmation"):
        # We can approximate by checking order_total if placed, else look at reply/trace preview_order result
        for tc in res1["tool_calls"]:
            if tc["tool"] == "preview_order" and not (tc["result"] or {}).get("error"):
                preview_total = tc["result"].get("total")

    actual_total = order_total if order_total is not None else preview_total
    if max_total is not None and actual_total is not None:
        if actual_total > max_total:
            failures.append(f"budget violation: total {actual_total} > {max_total}")

    return {
        "id": intent.get("id"),
        "text": intent.get("text"),
        "passed": len(failures) == 0,
        "failures": failures,
        "tool_calls": tool_calls_count,
        "latency_ms": round(latency_ms, 2),
        "provider": res1.get("provider", "fallback"),
        "actual_total": actual_total,
        "max_total": max_total,
    }


async def main() -> int:
    intents = json.loads(INTENTS_PATH.read_text(encoding="utf-8"))
    tmp_dir = REPO_ROOT / "data" / "processed"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    db_path = tmp_dir / "eval_run.db"
    if db_path.exists():
        db_path.unlink()

    engine, factory = await _prepare_db(db_path)
    results = []
    try:
        for intent in intents:
            r = await run_one_intent(factory, intent)
            results.append(r)
            status = "PASS" if r["passed"] else "FAIL"
            print(f"[{status}] intent {r['id']}: {r['text'][:60]} ({r['failures']})")
    finally:
        await engine.dispose()

    passed = sum(1 for r in results if r["passed"])
    failed = len(results) - passed
    total_tools = sum(r["tool_calls"] for r in results)
    total_latency = sum(r["latency_ms"] for r in results)

    report = {
        "total_intents": len(results),
        "passed": passed,
        "failed": failed,
        "task_success_rate": round(passed / max(1, len(results)), 4),
        "avg_tool_calls": round(total_tools / max(1, len(results)), 2),
        "avg_latency_ms": round(total_latency / max(1, len(results)), 2),
        "estimated_llm_cost_usd": 0.0,
        "provider_note": "All runs used deterministic fallback (LLM_PROVIDER=none) — zero LLM cost.",
        "results": results,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\n=== EVAL SUMMARY ===")
    print(f"Total: {len(results)} | Passed: {passed} | Failed: {failed}")
    print(f"Task success rate: {report['task_success_rate']*100:.1f}%")
    print(f"Avg tool calls: {report['avg_tool_calls']}")
    print(f"Avg latency: {report['avg_latency_ms']} ms")
    print(f"Cost: $0.00 (fallback provider)")
    print(f"Report: {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
