from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import run_agent_turn
from app.db.session import get_db
from app.schemas.agent import AgentChatRequest, AgentChatResponse
from app.security.auth import AuthContext, get_auth_context

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/chat", response_model=AgentChatResponse)
async def chat(
    body: AgentChatRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AgentChatResponse:
    result = await run_agent_turn(
        db,
        user_id=ctx.user.id,
        user_message=body.message,
        session_id=body.session_id,
    )
    return AgentChatResponse(**result)
