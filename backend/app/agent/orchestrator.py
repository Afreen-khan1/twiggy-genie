"""Main agent loop: load session, plan, execute tools, save messages."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.llm import plan_with_provider
from app.agent.state import SessionState
from app.mcp import tools as mcp_tools
from app.mcp.auth import current_user_id
from app.models import (
    ConversationMessage,
    ConversationSession,
    UserProfile,
)
from app.security.auth import new_id

CONFIRM_WORDS = {
    "yes", "y", "yeah", "yep", "confirm", "ok", "okay",
    "place", "place it", "place order", "order it",
    "go ahead", "do it", "sure", "proceed",
}

TOOL_HANDLERS = {
    "search_restaurants": mcp_tools.mcp_search_restaurants,
    "get_menu": mcp_tools.mcp_get_menu,
    "add_to_cart": mcp_tools.mcp_add_to_cart,
    "view_cart": mcp_tools.mcp_view_cart,
    "preview_order": mcp_tools.mcp_preview_order,
    "place_order": mcp_tools.mcp_place_order,
    "track_order": mcp_tools.mcp_track_order,
    "cancel_order": mcp_tools.mcp_cancel_order,
}


async def _get_or_create_session(
    db: AsyncSession, user_id: str, session_id: str | None
) -> ConversationSession:
    if session_id:
        sess = await db.get(ConversationSession, session_id)
        if sess is not None and sess.user_id == user_id:
            return sess
    sess = ConversationSession(id=new_id(), user_id=user_id)
    db.add(sess)
    await db.commit()
    await db.refresh(sess)
    return sess


def _load_state(sess: ConversationSession) -> SessionState:
    return SessionState(
        pending_confirmation_id=sess.pending_confirmation_id,
        pending_total=sess.pending_total,
        pending_extra_confirm=bool(sess.pending_extra_confirm),
        pending_order_id=sess.pending_order_id,
    )


def _save_state(sess: ConversationSession, state: SessionState) -> None:
    sess.pending_confirmation_id = state.pending_confirmation_id
    sess.pending_total = state.pending_total
    sess.pending_extra_confirm = bool(state.pending_extra_confirm)
    sess.pending_order_id = state.pending_order_id


def _is_confirm(msg: str) -> bool:
    return msg.strip().lower() in CONFIRM_WORDS


async def _execute_tool(name: str, args: dict) -> dict:
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return {"error": f"unknown tool {name}"}
    try:
        return await handler(**args)
    except Exception as e:
        return {"error": str(e)}


async def run_agent_turn(
    db: AsyncSession,
    user_id: str,
    user_message: str,
    session_id: str | None = None,
) -> dict:
    profile = await db.get(UserProfile, user_id)
    if profile is None:
        return {
            "session_id": session_id,
            "reply": "I cannot find your profile.",
            "tool_calls": [],
            "pending_confirmation": None,
        }

    sess = await _get_or_create_session(db, user_id, session_id)
    state = _load_state(sess)

    db.add(
        ConversationMessage(
            id=new_id(),
            session_id=sess.id,
            role="user",
            content=user_message,
        )
    )
    await db.commit()

    msgs_rows = (
        await db.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.session_id == sess.id)
            .order_by(ConversationMessage.created_at)
        )
    ).all()

    msg_list = [
        {
            "role": m.role,
            "content": m.content,
            "tool_name": m.tool_name,
            "tool_result": m.tool_result,
        }
        for m in msgs_rows
    ]

    trace: list[dict] = []
    provider_used = "fallback"

    tok = current_user_id.set(user_id)
    try:
        for _ in range(12):
            plan, provider_used = await plan_with_provider(msg_list, profile, state)

            if not plan.tool_calls:
                reply = plan.message or "What would you like to order?"
                db.add(
                    ConversationMessage(
                        id=new_id(),
                        session_id=sess.id,
                        role="assistant",
                        content=reply,
                    )
                )
                _save_state(sess, state)
                await db.commit()
                return {
                    "session_id": sess.id,
                    "reply": reply,
                    "tool_calls": trace,
                    "pending_confirmation": _pending_dict(state),
                    "provider": provider_used,
                }

            for tc in plan.tool_calls:
                if tc.name == "place_order":
                    guard = _place_guard(tc.args, user_message, state)
                    if guard is not None:
                        db.add(
                            ConversationMessage(
                                id=new_id(),
                                session_id=sess.id,
                                role="assistant",
                                content=guard,
                            )
                        )
                        _save_state(sess, state)
                        await db.commit()
                        return {
                            "session_id": sess.id,
                            "reply": guard,
                            "tool_calls": trace,
                            "pending_confirmation": _pending_dict(state),
                            "provider": provider_used,
                        }

                result = await _execute_tool(tc.name, tc.args)
                trace.append({"tool": tc.name, "args": tc.args, "result": result})

                db.add(
                    ConversationMessage(
                        id=new_id(),
                        session_id=sess.id,
                        role="tool",
                        content=None,
                        tool_name=tc.name,
                        tool_args=tc.args,
                        tool_result=result,
                    )
                )
                msg_list.append(
                    {
                        "role": "tool",
                        "content": None,
                        "tool_name": tc.name,
                        "tool_result": result,
                    }
                )
                # Update state as soon as we see a preview_order result
                if tc.name == "preview_order" and "confirmation_id" in result:
                    state.pending_confirmation_id = result["confirmation_id"]
                    state.pending_total = result.get("total")
                    state.pending_extra_confirm = bool(
                        result.get("requires_extra_confirm")
                    )
                if tc.name == "place_order" and "order_id" in result:
                    state.pending_confirmation_id = None
                    state.pending_order_id = result["order_id"]

        await db.commit()
        return {
            "session_id": sess.id,
            "reply": "I hit the tool-call limit. Please try a simpler request.",
            "tool_calls": trace,
            "pending_confirmation": _pending_dict(state),
            "provider": provider_used,
        }
    finally:
        current_user_id.reset(tok)


def _place_guard(args: dict, user_message: str, state: SessionState) -> str | None:
    """Server-side guard for place_order. Applied regardless of LLM output."""
    if not state.pending_confirmation_id:
        return (
            "I haven't shown you a preview yet. "
            "Tell me what to order and I'll set one up."
        )
    cid = args.get("confirmation_id")
    if cid != state.pending_confirmation_id:
        return (
            "That confirmation is not valid. "
            "Let me generate a fresh preview before placing."
        )
    if not _is_confirm(user_message):
        return (
            "Before I place the order, please confirm with 'yes' or 'place it'."
        )
    return None


def _pending_dict(state: SessionState) -> dict | None:
    if not state.pending_confirmation_id:
        return None
    return {
        "confirmation_id": state.pending_confirmation_id,
        "total": state.pending_total,
        "requires_extra_confirm": state.pending_extra_confirm,
    }
