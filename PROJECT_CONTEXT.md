# Negotiation Chatbot — Project Context

## What This Is
An AI-powered price negotiation engine that can be embedded into any e-commerce platform.
A buyer chats with an AI sales assistant ("Alex") and haggles over product prices in real time.
The system is designed to be **platform-agnostic** — swap in a Shopify, WooCommerce, or custom adapter and it works.

## Core Architecture
- **Backend**: FastAPI (Python), Redis for session storage, LLM-agnostic (supports Anthropic Claude, OpenAI/OpenRouter, Ollama)
- **Frontend**: React + Vite, two-column UI — product sidebar + chat window
- **Entry point**: `backend/main.py` → run with `uvicorn main:app --reload` from `backend/`
- **Frontend**: run with `npm run dev` from `frontend/` — `/demo` is the Engine Inspector

## Key Design Principle — Trust Boundary
> **The LLM only generates language. The engine owns all pricing logic.**

The LLM is NEVER trusted with price decisions. Every offer goes through `core/pricing_validator.py`
which deterministically decides: ACCEPT / COUNTER / REJECT_HARD / ALREADY_BEST / ABOVE_LIST.
The validated price is then injected into the LLM prompt so it can phrase a human response.

## Module Map
```
backend/
  main.py                     ← FastAPI app, lifespan, CORS, router registration
  core/
    config.py                 ← All settings via pydantic-settings / .env
    llm_client.py             ← BaseLLMClient + Anthropic / OpenAI / Ollama implementations
    negotiation_engine.py     ← State machine: GREETING→OFFER→COUNTER→ACCEPTED/REJECTED
    pricing_validator.py      ← All price math: effective_floor (single source), validate_offer, counter, parsing
    session_store.py          ← Redis-backed session persistence with sliding TTL (memory fallback in dev)
    memory_store.py           ← In-memory async Redis stand-in
    merchant_config.py        ← Shared per-product/merchant config keys + loader
  schemas/
    internal.py               ← Canonical domain models (NegotiationSession, Product, UserContext, LoyaltyProfile)
    api.py                    ← Public API request/response models (ChatRequest, ChatResponse, etc.)
  routers/
    chat.py                   ← POST /api/v1/chat, GET /api/v1/products
    deals.py                  ← POST /api/v1/confirm-deal, GET /api/v1/session/{id}
  adapters/
    base.py                   ← BaseAdapter ABC (get_product, get_user, confirm_order)
    registry.py               ← AdapterRegistry singleton — maps platform name → adapter
    mock/
      adapter.py              ← MockAdapter (reference implementation)
      db.py                   ← Hardcoded fashion catalog + 6 test users (GUEST through VIP)

frontend/
  src/
    api/client.js             ← Axios wrapper for all backend calls
    hooks/useNegotiation.js   ← Central React hook — owns all session/message/deal state
    pages/
      StorePage.jsx           ← Product grid + user loyalty selector (demo panel)
      NegotiatePage.jsx       ← Two-column negotiation view
      DemoPage.jsx            ← /demo Engine Inspector: chat + live engine trace (dev only)
    components/
      ChatWindow.jsx          ← Message list + input box
      PriceDisplay.jsx        ← Animated current price / discount display
      LoyaltyBadge.jsx        ← Shows user tier and boost info
      DealTimeline.jsx        ← Visual timeline of price offers across rounds
      ConfirmModal.jsx        ← Deal confirmation modal + success state
      ProductCard.jsx         ← Product grid card
```

## Data Flow (One Chat Turn)
1. User types a message → `useNegotiation.sendMessage()` → `POST /api/v1/chat`
2. Router resolves adapter (by `platform`) → loads/creates `NegotiationSession` from Redis
3. `NegotiationEngine.process_turn()`:
   a. Records user message in session history
   b. Tries to extract a price from the message (`extract_price_from_message`)
   c. If price found → `validate_offer()` returns a verdict + validated price
   d. Updates session state machine
   e. Builds system prompt (persona + product + loyalty context)
   f. Calls LLM with full conversation history → gets reply text
4. Session saved back to Redis
5. Response returned: `{ reply, state, price_info, loyalty_info, is_terminal, round_count }`

## User / Loyalty Context
- `UserContext` carries a `LoyaltyProfile` (tier: GUEST/REGULAR/SILVER/GOLD/VIP, purchase history, points)
- Loyalty affects BOTH:
  - **Pricing**: Higher tiers get extra discount headroom (e.g. VIP unlocks up to 11% extra)
  - **LLM tone**: System prompt tells Alex to treat VIPs with extra warmth, welcome back lapsed customers, etc.
- The loyalty boost is computed server-side in `LoyaltyProfile.loyalty_discount_boost_pct` — never from the LLM

## Adding a New Platform Adapter
1. Create `adapters/yourplatform/adapter.py`
2. Subclass `BaseAdapter`, implement `platform_name`, `get_product`, `get_user`, `confirm_order`
3. Register in `main.py` lifespan: `registry.register(YourPlatformAdapter(...))`
4. Pass `platform="yourplatform"` in API requests

## Resolved (Dec 2026)
- Price parser: "size 12" / "I paid 300 last time…" no longer read as offers (context filters + closest-to-keyword wins)
- Acceptable offer in the final round was answered with a LOWER "final price" → ACCEPT is now checked before the round limit
- Counter-offer could go UP when the buyer raised their offer → ask is now monotonic
- A buyer could pay more than the price already on the table → capped at the current ask
- One lowball ended the session and reset the price to list → 3 strikes, price held
- `/confirm-deal` (and the adapters) used the non-loyalty floor → rejected valid VIP deals; one `effective_floor()` is now used everywhere
- `/confirm-deal` was not idempotent → double-click created two orders
- Mock adapter overrode each product's own max discount / rounds with hard-coded defaults
- First message containing an offer was ignored
- Server crashed without Redis → in-memory fallback in development
- Missing LLM key crashed the first chat → template replies in development (fail fast in production)
- API base URL hardcoded; `vite.config` had no extension so the proxy never loaded
- No mobile layout on the negotiate page
- API tests failed (no X-API-Key) → rewritten as real end-to-end tests

## Still open / ideas
- Analytics events live in a capped Redis sorted set; a real store (Postgres) is Phase 3
- Output guard checks prices only; promises like "free shipping" are prevented by prompt rules, not code
- Shopify adapter is untested against a live store

## Environment Variables (.env in backend/)
```
LLM_PROVIDER=openai          # anthropic | openai | openrouter | ollama | none
LLM_MODEL=gpt-4o             # any model string for the chosen provider
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
REDIS_URL=redis://localhost:6379/0
SESSION_TTL_SECONDS=3600
APP_ENV=development          # development | staging | production
CORS_ORIGINS=http://localhost:5173
```
