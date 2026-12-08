"""
POST /confirm-deal — finalize a negotiated deal.
GET  /session/{session_id} — inspect session state.
"""
from __future__ import annotations
import logging

from fastapi import APIRouter, HTTPException, Depends, Security

from schemas.api import ConfirmDealRequest, DealConfirmation
from schemas.internal import NegotiationState
from core.session_store import SessionStore, get_store
from core.auth import get_merchant, MerchantContext
from adapters.registry import AdapterRegistry, get_registry
from adapters.base import OrderCreationError
from core.pricing_validator import effective_floor

logger = logging.getLogger(__name__)
router = APIRouter(tags=["deals"])


def store_dep() -> SessionStore:
    return get_store()

def registry_dep() -> AdapterRegistry:
    return get_registry()


@router.post("/confirm-deal", response_model=DealConfirmation)
async def confirm_deal(
    body:     ConfirmDealRequest,
    merchant: MerchantContext  = Security(get_merchant),
    store:    SessionStore     = Depends(store_dep),
    registry: AdapterRegistry = Depends(registry_dep),
) -> DealConfirmation:
    """
    Confirm a negotiated deal and create a platform order.
    Session must be in ACCEPTED state. Price is re-validated before order creation.
    """

    session = await store.get_session(merchant.merchant_id, body.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Dual ownership check: merchant must own the session, user must match
    if session.merchant_id != merchant.merchant_id:
        raise HTTPException(status_code=403, detail="Session does not belong to this merchant")
    if session.user.user_id != body.user_id:
        raise HTTPException(status_code=403, detail="User does not own this session")

    if session.state != NegotiationState.ACCEPTED:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot confirm deal in state: {session.state.value}. Must be 'accepted'.",
        )

    if session.deal_price is None:
        raise HTTPException(status_code=500, detail="Deal price not set on session")

    # Idempotency: a double-click or a client retry must not create a second
    # order. If this session was already confirmed, return the same result.
    if session.confirmation_code:
        logger.info("confirm-deal replay: session=%s code=%s", session.session_id, session.confirmation_code)
        return _confirmation(session)

    # Final price safety check (belt-and-suspenders). Uses the same
    # loyalty-aware floor as the engine — so a VIP's legitimately lower price
    # is not rejected at the very last step.
    floor, _ = effective_floor(
        session.product.pricing, session.user.loyalty.loyalty_discount_boost_pct,
    )
    if session.deal_price < floor - 0.005:
        logger.error(
            "PRICE VIOLATION: session=%s deal_price=%.2f floor=%.2f",
            session.session_id, session.deal_price, floor,
        )
        raise HTTPException(
            status_code=422,
            detail="Deal price is below minimum allowed. Contact support.",
        )

    try:
        adapter = registry.get(session.user.platform)
    except KeyError:
        raise HTTPException(status_code=500, detail="Platform adapter unavailable")

    try:
        session.confirmation_code = await adapter.confirm_order(
            user        = session.user,
            product     = session.product,
            final_price = session.deal_price,
            session_id  = session.session_id,
        )
    except OrderCreationError as e:
        raise HTTPException(status_code=422, detail=str(e))

    await store.save_session(session)

    logger.info(
        "Deal confirmed: session=%s code=%s price=%.2f",
        session.session_id, session.confirmation_code, session.deal_price,
    )
    return _confirmation(session)


def _confirmation(session) -> DealConfirmation:
    list_price   = session.product.pricing.list_price
    deal_price   = session.deal_price
    discount_pct = round(((list_price - deal_price) / list_price) * 100, 2)
    confirmation_code = session.confirmation_code

    return DealConfirmation(
        session_id        = session.session_id,
        product_id        = session.product.product_id,
        product_name      = session.product.name,
        original_price    = list_price,
        deal_price        = deal_price,
        discount_pct      = discount_pct,
        currency          = session.product.pricing.currency,
        confirmation_code = confirmation_code,
        message           = (
            f"Deal confirmed! You got {session.product.name} for "
            f"${deal_price:.2f} ({discount_pct:.1f}% off). "
            f"Order reference: {confirmation_code}"
        ),
    )


@router.get("/session/{session_id}")
async def get_session(
    session_id: str,
    merchant:   MerchantContext = Security(get_merchant),
    store:      SessionStore    = Depends(store_dep),
):
    """Retrieve current session state. Useful for frontend polling and debugging."""
    session = await store.get_session(merchant.merchant_id, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.merchant_id != merchant.merchant_id:
        raise HTTPException(status_code=403, detail="Session does not belong to this merchant")

    return {
        "session_id":    session.session_id,
        "state":         session.state.value,
        "round_count":   session.round_count,
        "current_price": session.current_price,
        "deal_price":    session.deal_price,
        "is_terminal":   session.is_terminal,
        "product": {
            "product_id": session.product.product_id,
            "name":       session.product.name,
            "list_price": session.product.pricing.list_price,
            "currency":   session.product.pricing.currency,
        },
        "user": {
            "user_id":  session.user.user_id,
            "name":     session.user.name,
            "platform": session.user.platform,
        },
        "history_count": len(session.history),
    }