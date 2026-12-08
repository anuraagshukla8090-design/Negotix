"""
FastAPI application entry point.

Run from the backend/ directory:
    uvicorn main:app --reload

Import style: All internal modules use ABSOLUTE imports (no leading dots).
This is required because uvicorn runs main.py directly, not as a package.
"""
from __future__ import annotations
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from core.session_store import get_store
from core.llm_client import get_llm_client
from adapters.registry import get_registry
from adapters.mock.adapter import MockAdapter
from routers.chat import router as chat_router
from routers.deals import router as deals_router
from routers.shopify_oauth import router as shopify_router, restore_shopify_adapters_from_redis
from routers.merchant import router as merchant_router

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level   = logging.DEBUG if settings.is_dev else logging.INFO,
    format  = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    stream  = sys.stdout,
)
logger = logging.getLogger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    logger.info("=== Negotiation Engine starting ===")
    logger.info("LLM provider: %s | model: %s", settings.llm_provider, settings.llm_model)
    logger.info("Platform adapter: %s", settings.platform_adapter)

    # 1. Connect to Redis
    store = get_store()
    await store.connect()

    # 1b. Resolve the LLM now: production fails fast on a missing key;
    #     development falls back to template replies with a warning.
    get_llm_client()

    # 2. Register adapters
    registry = get_registry()
    registry.register(MockAdapter())

    # 3. Restore Shopify shop connections persisted in Redis (survives restarts)
    shopify_count = await restore_shopify_adapters_from_redis()
    if shopify_count:
        logger.info("Restored %d Shopify shop(s) from Redis", shopify_count)

    logger.info("Registered platforms: %s", registry.list_platforms())
    logger.info("=== Ready ===")

    yield  # App is running

    # Shutdown
    await store.disconnect()
    logger.info("=== Negotiation Engine stopped ===")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title       = "Negotiation Engine API",
    description = (
        "Universal AI-powered negotiation backend. "
        "Platform-agnostic via adapter pattern. "
        "LLM generates language; pricing engine owns all numbers."
    ),
    version     = "1.0.0",
    lifespan    = lifespan,
    docs_url    = "/docs",
    redoc_url   = "/redoc",
)

# ── CORS ──────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins     = settings.cors_origins_list,
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(chat_router,    prefix="/api/v1")
app.include_router(deals_router,   prefix="/api/v1")
app.include_router(merchant_router)             # prefix already set in router
app.include_router(shopify_router)   # No /api/v1 prefix — OAuth URLs are top-level


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health", tags=["system"])
@app.get("/api/v1/health", tags=["system"], include_in_schema=False)
async def health():
    registry = get_registry()
    llm_on   = get_llm_client() is not None
    return {
        "status":    "ok",
        "version":   "1.0.0",
        "env":       settings.app_env,
        "platforms": registry.list_platforms(),
        "store":     get_store().backend,                 # "redis" | "memory"
        "llm": {
            "mode":     "llm" if llm_on else "template",
            "provider": settings.llm_provider,
            "model":    settings.llm_model if llm_on else None,
        },
    }


@app.get("/", tags=["system"])
async def root():
    return {"message": "Negotiation Engine API", "docs": "/docs"}


# ── Dev runner ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host    = "0.0.0.0",
        port    = 8000,
        reload  = settings.is_dev,
        workers = 1,
    )