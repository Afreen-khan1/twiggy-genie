\# ARCHITECTURE — TWIGGY GENIE



\## High-Level Diagram



```text

Browser (React/Vite/Tailwind on Cloudflare Pages)

&#x20;       |  REST /api/\*

&#x20;       v

FastAPI Backend (Render Docker)

&#x20;|-- /api/auth/\*        signup/login/logout

&#x20;|-- /api/eval/token    mandatory eval user + bearer token

&#x20;|-- /api/me            profile + addresses

&#x20;|-- /api/commerce/\*    search, menu, cart, preview, orders, cancel

&#x20;|-- /api/agent/chat    Genie multi-turn orchestrator

&#x20;+-- /mcp               Streamable HTTP + Bearer ASGI middleware

&#x20;       |

&#x20;       +-- Shared 8 MCP tool handlers (app/mcp/tools.py)

&#x20;       +-- Safety / pricing / ETA / confirmation services

&#x20;       v

Neon PostgreSQL (persistent)

