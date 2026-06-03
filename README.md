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
- **LLM Integrations**: Anthropic Claude, OpenAI (GPT-4o), Ollama (Local)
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
│   ├── main.py                 # FastAPI application entrypoint
│   ├── core/
│   │   ├── config.py           # Configuration & environment variable loading
│   │   ├── llm_client.py       # Base and concrete LLM client implementations
│   │   ├── negotiation_engine.py # Core session state machine
│   │   └── pricing_validator.py  # Offer parser and pricing rules
│   ├── schemas/
│   │   ├── internal.py         # Internal data representations
│   │   └── api.py              # Request and response models
│   ├── routers/
│   │   ├── chat.py             # Chat and product query endpoints
│   │   └── deals.py            # Deal confirmation and session utility endpoints
│   └── adapters/
│       ├── base.py             # Platform adapter base interface
│       ├── registry.py         # Adapter registry manager
│       └── mock/               # Mock adapter for catalog and test profiles
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   │   └── client.js       # API client configuration
│   │   ├── hooks/
│   │   │   └── useNegotiation.js # Negotiation state state-machine
│   │   ├── pages/
│   │   │   ├── StorePage.jsx   # Catalog landing & tier picker
│   │   │   └── NegotiatePage.jsx # Split-screen chat page
│   │   └── components/         # Modular UI controls (Timeline, Badges, etc.)
│   └── package.json
└── README.md                   # This project guide
```

---

## ⚙️ Getting Started

### Prerequisites
- **Python 3.10+**
- **Node.js 18+**
- **Redis Server** (running locally on port 6379, or config via `.env`)

---

### Backend Setup

1. **Navigate to the backend directory**:
   ```bash
   cd backend
   ```

2. **Create and activate a virtual environment**:
   ```bash
   python -m venv venv
   # On Windows:
   .\venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**:
   Create a `.env` file in the `backend/` directory:
   ```env
   LLM_PROVIDER=openai            # anthropic | openai | ollama
   LLM_MODEL=gpt-4o               # model tag
   OPENAI_API_KEY=your_openai_key
   REDIS_URL=redis://localhost:6379/0
   SESSION_TTL_SECONDS=3600
   APP_ENV=development
   CORS_ORIGINS=http://localhost:5173
   ```

5. **Start the FastAPI server**:
   ```bash
   uvicorn main:app --reload
   ```
   The backend will be running at `http://127.0.0.1:8000`.

---

### Frontend Setup

1. **Navigate to the frontend directory**:
   ```bash
   cd frontend
   ```

2. **Install node dependencies**:
   ```bash
   npm install
   ```

3. **Start the Vite development server**:
   ```bash
   npm run dev
   ```
   The frontend will be running at `http://localhost:5173`.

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
   - The current round count (concluding negotiation sessions after 5 rounds to prevent exhaustion).
3. **LLM Ingestion**: The validator's verdict (`ACCEPT`, `COUNTER`, etc.) and the computed counter-offer are injected into the LLM system prompt. The LLM's only task is to package this verdict into a natural, persuasive response.

---

## 🧪 Running Tests
You can run backend unit tests via `pytest` (ensure you are inside the `backend` folder with your virtual environment activated):
```bash
pytest
```
