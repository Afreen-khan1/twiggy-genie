from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.commerce import router as commerce_router
from app.api.routes.eval import router as eval_router
from app.api.routes.health import router as health_router
from app.api.routes.me import router as me_router
from app.core.config import settings
from app.mcp.server import get_mcp_app, mcp

_MCP_APP = get_mcp_app()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(me_router, prefix=settings.api_prefix)
app.include_router(eval_router, prefix=settings.api_prefix)
app.include_router(commerce_router, prefix=settings.api_prefix)


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "name": "TWIGGY GENIE",
        "docs": "/docs",
        "health": "/api/health",
        "mcp": "/mcp",
    }


# Mount MCP at root fallback AFTER all specific routes.
# Inner FastMCP route is exactly "/mcp", so POST /mcp matches directly
# with no redirect. The auth middleware guards /mcp paths only.
app.mount("/", _MCP_APP)
