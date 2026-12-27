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

```



\## MCP Architecture



\- Python MCP SDK v1 (`FastMCP`, `mcp<2`), Streamable HTTP, path `/mcp`.

\- Mounted at root fallback so exact `POST /mcp` works without 307 redirect.

\- Raw ASGI `MCPAuthMiddleware`: validates `Authorization: Bearer` via SHA-256 lookup in `sessions` (not revoked, not expired), sets `current\_user\_id` ContextVar.

\- `mcp.session\_manager.run()` started in FastAPI lifespan.



\## Confirmation Flow



1\. `preview\_order` validates cart, computes totals and ETA, creates `OrderConfirmation` with `expires\_at`, `cart\_version`, `snapshot\_hash`, `total\_amount`, `requires\_extra\_confirm`.

2\. `place\_order` verifies ownership, unconsumed, unexpired, current `cart\_version`, recalculated snapshot/total; atomically sets `consumed\_at`, creates `Order` + `OrderItem` snapshots + `OrderEvent`, clears cart.

3\. Total >= ₹2,000 requires `extra\_confirmed=true`.



\## Guardrail Flow



1\. Diet: `is\_dish\_allowed\_for\_diet(diet, veg\_type, jain\_friendly)` — 24-cell matrix.

2\. Allergens: canonical alias normalization.

3\. Availability: dish `is\_available` + restaurant `is\_open\_now` (IST).

4\. Budget: `total <= profile.budget` at preview and place.

5\. Prompt injection: `description\_is\_untrusted=true`, never in system prompts.

6\. Agent confirmation gate: `\_place\_guard` requires explicit last-message confirmation and matching pending confirmation id.



\## Database Schema



14 business tables: `restaurants`, `dishes`, `users`, `user\_profiles`, `sessions`, `addresses`, `carts`, `cart\_items`, `orders`, `order\_items`, `order\_events`, `order\_confirmations`, `conversation\_sessions`, `conversation\_messages`.



\## Trade-Offs



\- Opaque bearer tokens: instant revocation, DB lookup cost.

\- Deterministic fallback default: zero cost, reproducible evals; optional Gemini/Groq wrapper.

\- Single backend process: REST and MCP share the same tool handlers.

\- Render Free: 15-min spin-down; Neon persists data.

