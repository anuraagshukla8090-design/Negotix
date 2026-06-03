"""
MockAdapter — implements BaseAdapter using the local fashion DB.

This is the reference implementation and demo adapter.
To add Shopify: copy this structure, implement get_product/get_user/confirm_order
using the Shopify API, and register with the AdapterRegistry.
"""
from __future__ import annotations
import uuid
import logging
from datetime import datetime

from ..base import BaseAdapter, ProductNotFoundError, UserNotFoundError, OrderCreationError, NegotiationDisabledError
from schemas.internal import Product, UserContext, PricingRules
from .db import PRODUCTS, USERS

logger = logging.getLogger(__name__)

# Simulated confirmed orders (in-memory; use a real DB in production)
_confirmed_orders: dict[str, dict] = {}


class MockAdapter(BaseAdapter):

    @property
    def platform_name(self) -> str:
        return "mock"

    async def get_product(self, product_id: str) -> Product:
        product = PRODUCTS.get(product_id)
        if product is None:
            raise ProductNotFoundError(product_id)

        # Load per-product config from Redis (same key as Shopify adapter)
        config = await self._get_product_config(product_id)

        # Enforce negotiation toggle
        if not config["negotiation_enabled"]:
            logger.info("MockAdapter: negotiation disabled for product=%s", product_id)
            raise NegotiationDisabledError(product_id)

        # Apply max_discount_pct and max_rounds from merchant config
        if config["max_discount_pct"] != product.pricing.max_discount_pct \
                or config["max_rounds"] != product.pricing.max_rounds:
            # Return a copy with updated pricing rules
            updated_pricing = product.pricing.model_copy(update={
                "max_discount_pct": config["max_discount_pct"],
                "max_rounds":       config["max_rounds"],
            })
            product = product.model_copy(update={"pricing": updated_pricing})

        logger.debug("MockAdapter.get_product: %s", product_id)
        return product

    async def get_user(self, user_id: str) -> UserContext:
        # Auto-create guest user for any unknown ID
        user = USERS.get(user_id)
        if user is None:
            logger.debug("MockAdapter: unknown user %s, returning guest", user_id)
            return UserContext(user_id=user_id, platform="mock", name="Guest")
        return user

    async def confirm_order(
        self,
        user: UserContext,
        product: Product,
        final_price: float,
        session_id: str,
    ) -> str:
        """Simulate order creation. Returns a mock confirmation code."""
        # Validate price is still within bounds (double-check)
        floor = product.pricing.absolute_min_price
        if final_price < floor:
            raise OrderCreationError(
                f"Price ${final_price:.2f} is below minimum ${floor:.2f}"
            )

        confirmation_code = f"MOCK-{uuid.uuid4().hex[:8].upper()}"
        _confirmed_orders[confirmation_code] = {
            "confirmation_code": confirmation_code,
            "session_id":        session_id,
            "user_id":           user.user_id,
            "product_id":        product.product_id,
            "product_name":      product.name,
            "final_price":       final_price,
            "list_price":        product.pricing.list_price,
            "currency":          product.pricing.currency,
            "confirmed_at":      datetime.utcnow().isoformat(),
        }
        logger.info(
            "MockAdapter.confirm_order: code=%s user=%s product=%s price=%.2f",
            confirmation_code, user.user_id, product.product_id, final_price,
        )
        return confirmation_code

    async def health_check(self) -> bool:
        return len(PRODUCTS) > 0

    def list_products(self) -> list[Product]:
        return list(PRODUCTS.values())

    def get_order(self, confirmation_code: str) -> dict | None:
        return _confirmed_orders.get(confirmation_code)

    # ── Private helpers ───────────────────────────────────────────────────────

    async def _get_product_config(self, product_id: str) -> dict:
        """
        Load per-product negotiation config from Redis.
        Falls back to defaults if Redis is unavailable or key not set.
        Uses 'default' as the merchant_id since mock is single-tenant.
        """
        defaults = {
            "max_discount_pct":    20.0,
            "negotiation_enabled": True,
            "max_rounds":          4,
        }
        try:
            from core.session_store import get_store
            import json
            store = get_store()
            if store._client is None:
                return defaults
            # Use 'demo_merchant' to match the default dev API key → merchant_id mapping
            merchant_id = "demo_merchant"
            key = f"merchant:config:{merchant_id}:product:{product_id}"
            raw = await store._client.get(key)
            if raw:
                saved = json.loads(raw)
                defaults["max_discount_pct"]    = float(saved.get("max_discount_pct",    defaults["max_discount_pct"]))
                defaults["negotiation_enabled"] = bool(saved.get("negotiation_enabled",  defaults["negotiation_enabled"]))
                defaults["max_rounds"]           = int(saved.get("max_rounds",            defaults["max_rounds"]))
        except Exception:
            pass
        return defaults