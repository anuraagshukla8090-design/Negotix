"""
Merchant control panel API.

All endpoints require X-API-Key authentication (same as /chat).
All data is scoped to merchant.merchant_id.

Endpoints:
  GET  /merchant/products            — list products with negotiation config
  PUT  /merchant/products/{id}/config — update per-product pricing rules
  GET  /merchant/settings            — get persona / tone config
  PUT  /merchant/settings            — update persona / tone config
  GET  /merchant/analytics/recent    — last N negotiation events
  GET  /merchant/analytics/summary   — acceptance rate, avg discount, etc.
"""
from __future__ import annotations
import json
import logging

from fastapi import APIRouter, HTTPException, Depends, Security
from pydantic import BaseModel, Field

from core.auth import get_merchant, MerchantContext
from core.session_store import SessionStore, get_store
from adapters.registry import AdapterRegistry, get_registry

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/merchant", tags=["merchant"])


# ── Request / Response models ─────────────────────────────────────────────────

class ProductConfig(BaseModel):
    """Per-product negotiation configuration set by the merchant."""
    max_discount_pct:    float = Field(20.0, ge=0.0, le=60.0)
    negotiation_enabled: bool  = True
    max_rounds:          int   = Field(4, ge=1, le=10)


class MerchantSettings(BaseModel):
    """Merchant-level persona and tone settings."""
    agent_name: str  = Field("Alex", min_length=1, max_length=32)
    agent_tone: str  = Field(
        "friendly",
        description="One of: friendly, professional, casual, enthusiastic"
    )
    welcome_message: str = Field(
        "",
        max_length=500,
        description="Custom greeting shown at the start of every negotiation"
    )


class AnalyticsSummary(BaseModel):
    total_negotiations:  int
    total_accepted:      int
    total_rejected:      int
    acceptance_rate_pct: float
    avg_discount_pct:    float
    avg_rounds:          float


# ── Dependency helpers ────────────────────────────────────────────────────────

def store_dep() -> SessionStore:
    return get_store()

def registry_dep() -> AdapterRegistry:
    return get_registry()


# ── Products ──────────────────────────────────────────────────────────────────

@router.get("/products")
async def list_merchant_products(
    platform: str = "mock",
    merchant: MerchantContext  = Security(get_merchant),
    store:    SessionStore     = Depends(store_dep),
    registry: AdapterRegistry  = Depends(registry_dep),
):
    """
    List all products available for this merchant's platform with their
    current negotiation configuration (max discount, enabled/disabled).
    """
    try:
        adapter = registry.get(platform)
    except KeyError:
        raise HTTPException(status_code=400, detail=f"Unknown platform: {platform!r}")

    if not hasattr(adapter, "list_products"):
        raise HTTPException(status_code=501, detail="Product listing not supported for this adapter")

    products = adapter.list_products()

    # Attach per-product config from Redis
    result = []
    for p in products:
        config = await _get_product_config(store, merchant.merchant_id, p.product_id)
        result.append({
            "product_id":   p.product_id,
            "name":         p.name,
            "category":     p.category,
            "image_url":    p.image_url,
            "list_price":   p.pricing.list_price,
            "currency":     p.pricing.currency,
            "inventory":    p.inventory,
            "config":       config,
        })

    return {"products": result, "merchant_id": merchant.merchant_id}


@router.put("/products/{product_id}/config")
async def update_product_config(
    product_id: str,
    body:       ProductConfig,
    merchant:   MerchantContext = Security(get_merchant),
    store:      SessionStore    = Depends(store_dep),
):
    """
    Set negotiation configuration for a specific product.
    Config is stored in Redis and read by the Shopify adapter on every get_product() call.
    """
    if not store._client:
        raise HTTPException(status_code=503, detail="Store unavailable")

    key = _product_config_key(merchant.merchant_id, product_id)
    await store._client.set(key, body.model_dump_json())

    logger.info(
        "Product config updated: merchant=%s product=%s discount=%.0f%% enabled=%s",
        merchant.merchant_id, product_id, body.max_discount_pct, body.negotiation_enabled,
    )
    return {"ok": True, "product_id": product_id, "config": body}


# ── Merchant settings ─────────────────────────────────────────────────────────

@router.get("/settings", response_model=MerchantSettings)
async def get_merchant_settings(
    merchant: MerchantContext = Security(get_merchant),
    store:    SessionStore    = Depends(store_dep),
):
    """Get merchant's agent persona and tone settings."""
    config = await _get_merchant_settings(store, merchant.merchant_id)
    return config


@router.put("/settings", response_model=MerchantSettings)
async def update_merchant_settings(
    body:     MerchantSettings,
    merchant: MerchantContext = Security(get_merchant),
    store:    SessionStore    = Depends(store_dep),
):
    """Update merchant's agent persona and tone settings."""
    if not store._client:
        raise HTTPException(status_code=503, detail="Store unavailable")

    key = _settings_key(merchant.merchant_id)
    await store._client.set(key, body.model_dump_json())

    logger.info(
        "Merchant settings updated: merchant=%s agent_name=%s tone=%s",
        merchant.merchant_id, body.agent_name, body.agent_tone,
    )
    return body


# ── Analytics ─────────────────────────────────────────────────────────────────

@router.get("/analytics/recent")
async def get_recent_activity(
    limit:    int             = 50,
    merchant: MerchantContext = Security(get_merchant),
    store:    SessionStore    = Depends(store_dep),
):
    """Return the most recent negotiation events for this merchant."""
    limit   = min(max(1, limit), 200)
    events  = await store.get_recent_events(merchant.merchant_id, limit=limit)
    return {
        "events": [
            {
                "event_id":       e.event_id,
                "session_id":     e.session_id,
                "product_id":     e.product_id,
                "platform":       e.platform,
                "event_type":     e.event_type,
                "state":          e.state_after.value,
                "round_count":    e.round_count,
                "validated_price": e.validated_price,
                "discount_pct":   e.discount_pct,
                "loyalty_tier":   e.loyalty_tier,
                "occurred_at":    e.occurred_at.isoformat(),
            }
            for e in events
        ],
        "count": len(events),
    }


@router.get("/analytics/summary", response_model=AnalyticsSummary)
async def get_analytics_summary(
    merchant: MerchantContext = Security(get_merchant),
    store:    SessionStore    = Depends(store_dep),
):
    """Compute aggregate metrics across all stored negotiation events."""
    events = await store.get_recent_events(merchant.merchant_id, limit=1000)

    if not events:
        return AnalyticsSummary(
            total_negotiations=0, total_accepted=0, total_rejected=0,
            acceptance_rate_pct=0.0, avg_discount_pct=0.0, avg_rounds=0.0,
        )

    # Count only terminal events for rates
    terminal   = [e for e in events if e.event_type in ("accepted", "rejected")]
    accepted   = [e for e in terminal if e.event_type == "accepted"]
    rejected   = [e for e in terminal if e.event_type == "rejected"]

    acc_rate   = (len(accepted) / len(terminal) * 100) if terminal else 0.0
    avg_disc   = (
        sum(e.discount_pct for e in accepted) / len(accepted)
        if accepted else 0.0
    )
    avg_rounds = (
        sum(e.round_count for e in terminal) / len(terminal)
        if terminal else 0.0
    )

    return AnalyticsSummary(
        total_negotiations  = len(terminal),
        total_accepted      = len(accepted),
        total_rejected      = len(rejected),
        acceptance_rate_pct = round(acc_rate, 1),
        avg_discount_pct    = round(avg_disc, 1),
        avg_rounds          = round(avg_rounds, 1),
    )


# ── Private helpers ───────────────────────────────────────────────────────────

def _product_config_key(merchant_id: str, product_id: str) -> str:
    return f"merchant:config:{merchant_id}:product:{product_id}"

def _settings_key(merchant_id: str) -> str:
    return f"merchant:settings:{merchant_id}"


async def _get_product_config(
    store: SessionStore,
    merchant_id: str,
    product_id: str,
) -> dict:
    """Return product negotiation config from Redis, or defaults."""
    defaults = ProductConfig().model_dump()
    if not store._client:
        return defaults
    try:
        raw = await store._client.get(_product_config_key(merchant_id, product_id))
        if raw:
            return json.loads(raw)
    except Exception:
        pass
    return defaults


async def _get_merchant_settings(
    store: SessionStore,
    merchant_id: str,
) -> MerchantSettings:
    """Return merchant settings from Redis, or defaults."""
    if not store._client:
        return MerchantSettings()
    try:
        raw = await store._client.get(_settings_key(merchant_id))
        if raw:
            return MerchantSettings.model_validate_json(raw)
    except Exception:
        pass
    return MerchantSettings()
