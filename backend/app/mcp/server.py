"""MCP server: FastMCP (v1 SDK) with the 8 mandatory tools."""
from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from app.mcp import tools as t
from app.mcp.auth import MCPAuthMiddleware

try:
    from mcp.server.transport_security import TransportSecuritySettings
    _has_ts = True
except ImportError:
    TransportSecuritySettings = None  # type: ignore
    _has_ts = False

_allowed_env = os.environ.get("MCP_ALLOWED_HOSTS", "")
_allowed = [h.strip() for h in _allowed_env.split(",") if h.strip()]

# Exact Render hostname (wildcards like *.onrender.com are NOT matched by the SDK)
_render_host = "twiggy-genie-api-wzs2.onrender.com"
_defaults = [
    "localhost",
    "localhost:*",
    "127.0.0.1",
    "127.0.0.1:*",
    _render_host,
    f"{_render_host}:*",
]
_allowed_hosts = list(dict.fromkeys(_defaults + _allowed))

if _has_ts:
    mcp = FastMCP(
        "twiggy-genie",
        streamable_http_path="/mcp",
        stateless_http=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=bool(_allowed),
            allowed_hosts=_allowed_hosts,
        ),
    )
else:
    mcp = FastMCP(
        "twiggy-genie",
        streamable_http_path="/mcp",
        stateless_http=True,
    )


@mcp.tool()
async def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_eta_minutes: int | None = None,
    max_dish_price: int | None = None,
    min_rating: float | None = None,
    open_now: bool | None = None,
    price_band: int | None = None,
) -> dict:
    """Search restaurants matching the user's constraints."""
    return await t.mcp_search_restaurants(
        city=city, cuisine=cuisine, veg_only=veg_only,
        jain_only=jain_only, max_eta_minutes=max_eta_minutes,
        max_dish_price=max_dish_price, min_rating=min_rating,
        open_now=open_now, price_band=price_band,
    )


@mcp.tool()
async def get_menu(restaurant_id: str) -> dict:
    """Get a restaurant's menu, filtered for safety."""
    return await t.mcp_get_menu(restaurant_id)


@mcp.tool()
async def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the user's cart. Server validates safety."""
    return await t.mcp_add_to_cart(dish_id, quantity)


@mcp.tool()
async def view_cart() -> dict:
    """Return the user's current cart with subtotal, fee, tax, total, ETA."""
    return await t.mcp_view_cart()


@mcp.tool()
async def preview_order(address_id: str | None = None) -> dict:
    """Validate the cart and generate a short-lived confirmation_id."""
    return await t.mcp_preview_order(address_id)


@mcp.tool()
async def place_order(
    confirmation_id: str,
    extra_confirmed: bool = False,
    address_id: str | None = None,
) -> dict:
    """Place the order. Requires a valid, unexpired confirmation_id."""
    return await t.mcp_place_order(confirmation_id, extra_confirmed, address_id)


@mcp.tool()
async def track_order(order_id: str) -> dict:
    """Track an order's current status and event history."""
    return await t.mcp_track_order(order_id)


@mcp.tool()
async def cancel_order(order_id: str) -> dict:
    """Cancel an order if it is still in PLACED or ACCEPTED state."""
    return await t.mcp_cancel_order(order_id)


_ASGI_APP = None


def get_mcp_app():
    global _ASGI_APP
    if _ASGI_APP is None:
        _ASGI_APP = MCPAuthMiddleware(mcp.streamable_http_app())
    return _ASGI_APP
