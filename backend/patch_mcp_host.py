"""Allow HF Space hostname in MCP DNS-rebinding protection."""
from pathlib import Path

p = Path(__file__).resolve().parent / "app" / "mcp" / "server.py"
text = p.read_text(encoding="utf-8")

old = '''from mcp.server.fastmcp import FastMCP

from app.mcp import tools as t
from app.mcp.auth import MCPAuthMiddleware

mcp = FastMCP(
    "twiggy-genie",
    streamable_http_path="/mcp",
    stateless_http=True,
)'''

new = '''import os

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
_local = ["localhost:*", "127.0.0.1:*", "localhost", "127.0.0.1"]
_allowed_hosts = list(set(_local + _allowed))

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
    )'''

if old not in text:
    raise SystemExit("expected block not found in server.py")

p.write_text(text.replace(old, new, 1), encoding="utf-8")
print("patched app/mcp/server.py")