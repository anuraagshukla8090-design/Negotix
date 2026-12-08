# 🤝 Negotiation Chatbot — AI Sales Agent

An intelligent, platform-agnostic price negotiation engine designed to embed seamlessly into any e-commerce platform. Buyers engage with an AI sales assistant ("Alex") to negotiate product prices in real-time, backed by deterministic pricing validation rules.

---

## 🚀 Overview

Negotiation Chatbot bridges the gap between conversational AI and rigid e-commerce pricing policies. While the AI generates natural, context-aware dialogue, a deterministic pricing validator ensures that no discount exceeds authorized thresholds.

### Key Features
- **Deterministic Trust Boundary**: The LLM *only* handles dialogue. Pricing logic is run through a Python-based state machine and validator.
- **Platform Agnostic**: Features an extensible adapter architecture (with a built-in Mock Adapter and catalog) to easily plug into Shopify, WooCommerce, or custom platforms.
- **Loyalty-Tier Discounts**: Incorporates buyer profile tiers (GUEST, REGULAR, SILVER, GOLD, VIP) to dynamically adjust discount limits and shape the LLM's conversational warmth.
- **Beautiful Two-Column UI**: A responsive interface displaying the product details/offer timeline side-by-side with an interactive chat window.
- **Session Persistence**: Redis-backed session management with sliding Time-To-Live (TTL).
- **Zero-Setup Dev Mode**: No Redis? Falls back to an in-memory store. No LLM key? Deterministic template replies. Clone, install, run.
- **Engine Inspector (`/demo`)**: A live view of every turn — parsed offer, verdict, price ladder with the private floor — that makes the trust boundary visible.
- **Output Guard**: If the LLM's reply quotes any price the engine didn't approve, the reply is discarded and a template is sent instead.

---

## 🏗️ Architecture & Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor Buyer as Buyer (UI)
    participant API as FastAPI Router
    participant Engine as Negotiation Engine
    participant Validator as Pricing Validator
    participant LLM as LLM Client (Claude/GPT)
    participant Redis as Redis Store

    Buyer->>API: Send message (POST /api/v1/chat)
    API->>Redis: Retrieve or Initialize Session
    API->>Engine: Process turn with User Context
    Engine->>Validator: Extract & Validate Offer Price
    Validator-->>Engine: Verdict (ACCEPT | COUNTER | REJECT | ALREADY_BEST)
    Engine->>LLM: Generate conversational response (with pricing details & constraints)
    LLM-->>Engine: Return natural response text
    Engine->>Redis: Persist updated Session State
    Engine-->>API: Return API response
    API-->>Buyer: Update UI (Chat window + Price timeline)
```

---

## 🛠️ Tech Stack

### Backend
- **Framework**: FastAPI (Python 3.10+)
- **Session Storage**: Redis
- **LLM Integrations**: Anthropic Claude, OpenAI (GPT-4o), OpenRouter, Ollama (Local), or `none` (templates)
- **Configuration**: Pydantic Settings

### Frontend
- **Framework**: React (Vite, JS)
- **Styling**: Modern Vanilla CSS (featuring glassmorphism, smooth animations, and rich color palettes)
- **API Client**: Axios

---

## 📂 Project Structure

```
negotiation/
├── backend/
│   ├── main.py                   # FastAPI app: lifespan, CORS, routers, /health
│   ├── core/
│   │   ├── pricing_validator.py  # ALL price math: effective_floor, validate_offer, counter, price parsing
│   │   ├── negotiation_engine.py # State machine + prompt building + output guard
│   │   ├── llm_client.py         # Anthropic / OpenAI / OpenRouter / Ollama, or None (templates)
│   │   ├── session_store.py      # Redis sessions with sliding TTL (in-memory fallback in dev)
│   │   ├── memory_store.py       # Tiny async Redis stand-in used when Redis isn't running
│   │   ├── merchant_config.py    # Per-product / per-merchant config keys, shared by API + adapters
│   │   ├── auth.py               # X-API-Key → merchant (constant-time compare)
│   │   └── config.py             # Settings from env / .env
│   ├── schemas/                  # internal.py (domain models) · api.py (request/response)
│   ├── routers/                  # chat · deals · merchant (dashboard API) · shopify_oauth
│   ├── adapters/                 # base.py interface · registry · mock/ · shopify/
│   ├── tests/                    # 66 tests, no network: unit + full API flows
│   └── .env.example
├── frontend/
│   ├── index.html · vite.config.js
│   └── src/
│       ├── main.jsx · App.jsx · global.css
│       ├── api/client.js         # Axios wrapper (relative /api/v1 → Vite proxy)
│       ├── hooks/useNegotiation.js
│       ├── data/demoUsers.js     # Demo customers, one per loyalty tier
│       ├── pages/                # StorePage · NegotiatePage · DemoPage (/demo) · WidgetPage · MerchantDashboard
│       └── components/
└── README.md
```

---

## ⚙️ Getting Started

### Quick start (Windows, one command)
```powershell
.\start.ps1
```
Starts the backend and frontend together and opens the Engine Inspector (`/demo`). `Ctrl+C` stops both.
The first run also creates the virtualenv, installs dependencies and creates `backend\.env`.
If PowerShell blocks scripts, run `powershell -ExecutionPolicy Bypass -File .\start.ps1` instead.

The manual steps below do the same thing by hand (and work on macOS/Linux).

### Prerequisites
- **Python 3.10+** and **Node.js 18+**
- Optional: **Redis** (otherwise an in-memory store is used in development)
- Optional: an **LLM API key** (otherwise replies come from deterministic templates)

### Backend
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env  (edit to add an LLM key)
uvicorn main:app --reload         # http://127.0.0.1:8000  ·  docs at /docs
```

`GET /health` tells you which mode you're in: `"store": "redis" | "memory"` and `"llm": {"mode": "llm" | "template"}`.

### Frontend
```bash
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

| URL | What it is |
|---|---|
| `/` | Store — pick a customer tier and a product |
| `/negotiate/:id` | Shopper negotiation view |
| `/demo` | **Engine Inspector** — chat + live engine trace (dev only) |
| `/dashboard` | Merchant control panel (discounts, persona, analytics) |
| `/widget` | Embeddable widget (iframe) |

The frontend calls `/api/v1/...` relative URLs; Vite proxies them to `localhost:8000` (see `vite.config.js`). Set `VITE_API_URL` to point elsewhere.

---

## 🔒 The Trust Boundary Principle

```
                   Conversation Text Loop
             ┌────────────────────────────────┐
             │                                │
             ▼                                │
     [ User Message ] ──► [ Price Parser ]    │
                                 │            │
                         (Extracted Price)    │
                                 │            │
                                 ▼            │
                     [ Pricing Validator ]    │
                                 │            │
                             (Verdict)        │
                                 │            │
                                 ▼            │
                   [ Prompt Augmentation ] ───┘
```

1. **Extraction**: The chatbot uses flexible string parsing and regular expressions to identify pricing offers within buyer messages.
2. **Validation**: The pricing validator checks the proposed offer against:
   - The product's list price and hard floor.
   - The user's loyalty discount boost (configured by their VIP/Silver/Gold tier profile).
   - The current round count (after `max_rounds` the floor becomes the final offer).
   - The current ask: the seller's price never goes up, and a buyer never pays more than a price already offered.
3. **LLM Ingestion**: The validator's verdict (`ACCEPT`, `COUNTER`, etc.) and the computed counter-offer are injected into the LLM system prompt. The LLM's only task is to package this verdict into a natural, persuasive response.
4. **Output Guard**: Every dollar amount in the LLM's reply is checked against the engine-approved prices. Any stray number → the reply is replaced by a deterministic template.

---

## 🧪 Running Tests
From `backend/` with the virtualenv active:
```bash
pytest
```
Tests are hermetic (`tests/conftest.py` forces `LLM_PROVIDER=none` and `REDIS_URL=memory://`): no network, no Redis, no API key needed.
