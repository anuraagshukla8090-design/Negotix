"""
Per-merchant configuration stored in the key-value store.

One place for the key formats and parsing, shared by the merchant API
(writes) and the platform adapters (reads) so they can't drift apart.
"""
from __future__ import annotations
import json
import logging

logger = logging.getLogger(__name__)


def product_config_key(merchant_id: str, product_id: str) -> str:
    return f"merchant:config:{merchant_id}:product:{product_id}"


def settings_key(merchant_id: str) -> str:
    return f"merchant:settings:{merchant_id}"


async def load_product_config(
    merchant_id: str,
    product_id: str,
    *,
    max_discount_pct: float = 20.0,
    max_rounds: int = 4,
) -> dict:
    """
    Return {max_discount_pct, negotiation_enabled, max_rounds} for a product.
    Missing keys, a missing store or bad data all fall back to the given defaults:
    a config read must never break a negotiation.
    """
    config = {
        "max_discount_pct":    float(max_discount_pct),
        "negotiation_enabled": True,
        "max_rounds":          int(max_rounds),
    }
    try:
        from core.session_store import get_store
        kv = get_store().redis
        if kv is None:
            return config
        raw = await kv.get(product_config_key(merchant_id, product_id))
        if raw:
            saved = json.loads(raw)
            config["max_discount_pct"]    = float(saved.get("max_discount_pct", config["max_discount_pct"]))
            config["negotiation_enabled"] = bool(saved.get("negotiation_enabled", True))
            config["max_rounds"]          = int(saved.get("max_rounds", config["max_rounds"]))
    except Exception as exc:
        logger.warning("Could not load product config for %s (using defaults): %s", product_id, exc)
    return config
