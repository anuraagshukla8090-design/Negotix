"""
POST /chat — main negotiation endpoint.
GET  /products — list available products (convenience for frontend).
"""
from __future__ import annotations
import logging
import uuid
import asyncio

from fastapi import APIRouter, HTTPException, Depends, Security

from schemas.api import ChatRequest, ChatResponse, PriceInfo, LoyaltyInfo
from schemas.internal import NegotiationSession, NegotiationState, UserContext, NegotiationEvent
from core.negotiation_engine import NegotiationEngine
from core.llm_client import get_llm_client
from core.session_store import SessionStore, get_store
from adapters.registry import AdapterRegistry, get_registry
from core.auth import get_merchant, MerchantContext
from core.config import settings
from adapters.base import ProductNotFoundError, UserNotFoundError, NegotiationDisabledError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["negotiation"])


# ── Dependency helpers ────────────────────────────────────────────────────────

def engine_dep() -> NegotiationEngine:
    return NegotiationEngine(get_llm_client())

def store_dep() -> SessionStore:
    return get_store()

def registry_dep() -> AdapterRegistry:
    return get_registry()


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/chat", response_model=ChatResponse)
async def chat(
    body:     ChatRequest,
    merchant: MerchantContext   = Security(get_merchant),
    engine:   NegotiationEngine  = Depends(engine_dep),
    store:    SessionStore        = Depends(store_dep),
    registry: AdapterRegistry    = Depends(registry_dep),
) -> ChatResponse:
    """
    Process one message in a negotiation session.
    - If session_id is None, starts a new session.
    - Returns LLM reply + validated price info + current state.
    """

    # 1. Resolve adapter for this platform
    try:
        adapter = registry.get(body.platform)
    except KeyError:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {body.platform!r}")

    # 2. Fetch or resume session
    session = await _resolve_session(body, store, adapter, merchant.merchant_id)

    if session.is_terminal:
        raise HTTPException(
            status_code=409,
            detail=f"Session {session.session_id} is already in terminal state: {session.state.value}",
        )

    # 3. Run negotiation engine
    result = await engine.process_turn(session, body.message)

    # 4. Persist updated session
    await store.save_session(result.session)

    # 4b. Emit analytics event (fire-and-forget — never blocks the response)
    asyncio.create_task(_emit_event(store, result, merchant.merchant_id, body))

    logger.info(
        "chat: merchant=%s session=%s state=%s round=%d",
        merchant.merchant_id, result.session.session_id,
        result.session.state.value, result.session.round_count,
    )

    # 5. Build response
    list_price = result.session.product.pricing.list_price
    loyalty    = result.session.user.loyalty
    return ChatResponse(
        session_id   = result.session.session_id,
        reply        = result.reply,
        state        = result.session.state,
        price_info   = PriceInfo(
            list_price    = list_price,
            current_offer = result.validated_price,
            discount_pct  = result.discount_pct,
            currency      = result.session.product.pricing.currency,
        ),
        loyalty_info = LoyaltyInfo(
            tier               = loyalty.tier.value,
            total_purchases    = loyalty.total_purchases,
            total_spent        = loyalty.total_spent,
            loyalty_points     = loyalty.loyalty_points,
            discount_boost_pct = loyalty.loyalty_discount_boost_pct,
        ),
        is_terminal  = result.session.is_terminal,
        round_count  = result.session.round_count,
        # The trace includes the private price floor, so it is only exposed in
        # development — it powers the /demo "Engine Inspector" page.
        metadata     = {"engine_trace": result.trace} if settings.is_dev else {},
    )


@router.get("/products")
async def list_products(
    platform: str = "mock",
    registry: AdapterRegistry = Depends(registry_dep),
):
    """List products available on the platform (mock returns full catalog)."""
    try:
        adapter = registry.get(platform)
    except KeyError:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {platform!r}")

    if hasattr(adapter, "list_products"):
        products = adapter.list_products()
        return {
            "products": [
                {
                    "product_id":   p.product_id,
                    "name":         p.name,
                    "description":  p.description,
                    "category":     p.category,
                    "image_url":    p.image_url,
                    "list_price":   p.pricing.list_price,
                    "currency":     p.pricing.currency,
                    "inventory":    p.inventory,
                    "metadata":     p.metadata,
                }
                for p in products
            ]
        }
    raise HTTPException(status_code=501, detail="Product listing not supported for this adapter")


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _resolve_session(
    body:        ChatRequest,
    store:       SessionStore,
    adapter,
    merchant_id: str,
) -> NegotiationSession:
    """Return existing session or create a new one, scoped to merchant_id."""

    # Try to resume by explicit session_id
    if body.session_id:
        session = await store.get_session(merchant_id, body.session_id)
        if session:
            # Ownership check: the session must belong to this merchant
            if session.merchant_id != merchant_id:
                raise HTTPException(status_code=403, detail="Session does not belong to this merchant.")
            return session
        raise HTTPException(status_code=404, detail=f"Session not found: {body.session_id}")

    # Check for an existing active session for this user+product under this merchant
    existing_id = await store.find_active_session(
        merchant_id, body.user_id, body.product_id, body.platform
    )
    if existing_id:
        session = await store.get_session(merchant_id, existing_id)
        if session and not session.is_terminal:
            logger.info("Resuming session %s (merchant=%s)", existing_id, merchant_id)
            return session

    # Create new session
    try:
        product = await adapter.get_product(body.product_id)
    except NegotiationDisabledError:
        raise HTTPException(
            status_code=409,
            detail="Negotiation is not available for this product.",
        )
    except ProductNotFoundError:
        raise HTTPException(status_code=404, detail=f"Product not found: {body.product_id}")

    try:
        user = await adapter.get_user(body.user_id)
    except UserNotFoundError:
        raise HTTPException(status_code=404, detail=f"User not found: {body.user_id}")

    session = NegotiationSession(
        session_id    = store.new_session_id(),
        merchant_id   = merchant_id,
        user          = user,
        product       = product,
        current_price = product.pricing.list_price,
    )

    # Snapshot merchant persona settings at session-start so every turn is consistent
    # and there's no per-turn Redis hit for settings.
    try:
        from routers.merchant import _get_merchant_settings
        ms = await _get_merchant_settings(store, merchant_id)
        session.platform_metadata["agent_name"]      = ms.agent_name
        session.platform_metadata["agent_tone"]      = ms.agent_tone
        session.platform_metadata["welcome_message"] = ms.welcome_message
    except Exception as exc:
        logger.warning("Could not load merchant settings (non-fatal): %s", exc)

    await store.create_session(session)
    logger.info(
        "New session created: %s for merchant=%s user=%s product=%s",
        session.session_id, merchant_id, body.user_id, body.product_id,
    )
    return session


async def _emit_event(store: SessionStore, result, merchant_id: str, body) -> None:
    """
    Build and persist a NegotiationEvent after each chat turn.
    Called as an asyncio.create_task — failures are logged but never propagated.
    """
    try:
        session = result.session
        event = NegotiationEvent(
            event_id        = str(uuid.uuid4()),
            merchant_id     = merchant_id,
            session_id      = session.session_id,
            user_id         = session.user.user_id,
            product_id      = session.product.product_id,
            platform        = session.user.platform,
            event_type      = "accepted" if session.state.value == "accepted"
                              else "rejected" if session.state.value == "rejected"
                              else "turn",
            state_after     = session.state,
            round_count     = session.round_count,
            offered_price   = result.offered_price,
            validated_price = result.validated_price,
            discount_pct    = result.discount_pct,
            loyalty_tier    = session.user.loyalty.tier.value,
        )
        await store.emit_event(event)
    except Exception as exc:
        logger.warning("_emit_event failed (non-fatal): %s", exc)
