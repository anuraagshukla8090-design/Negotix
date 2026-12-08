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
from schemas.internal import Product, UserContext
from .db import PRODUCTS, USERS
from core.merchant_config import load_product_config
from core.pricing_validator import effective_floor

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

        # Per-product config set in the merchant dashboard. The mock store is
        # single-tenant, so it reads the default dev merchant's config.
        config = await load_product_config(
            "demo_merchant", product_id,
            max_discount_pct = product.pricing.max_discount_pct,
            max_rounds       = product.pricing.max_rounds,
        )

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
        # Validate price is still within bounds (double-check). Uses the same
        # loyalty-aware floor as the engine, so loyalty deals aren't rejected here.
        floor, _ = effective_floor(product.pricing, user.loyalty.loyalty_discount_boost_pct)
        if final_price < floor - 0.005:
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
