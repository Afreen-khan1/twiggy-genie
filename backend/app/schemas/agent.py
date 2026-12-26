from __future__ import annotations

from pydantic import BaseModel, Field


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None


class AgentToolCallView(BaseModel):
    tool: str
    args: dict
    result: dict


class PendingConfirmationView(BaseModel):
    confirmation_id: str
    total: int | None
    requires_extra_confirm: bool


class AgentChatResponse(BaseModel):
    session_id: str
    reply: str
    tool_calls: list[AgentToolCallView]
    pending_confirmation: PendingConfirmationView | None = None
    provider: str = "fallback"
