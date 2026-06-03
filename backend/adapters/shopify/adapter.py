"""
ShopifyAdapter — integrates the negotiation engine with any Shopify store.

Implements BaseAdapter using Shopify Admin REST API 2024-01.

Order creation strategy: Discount Codes
  When a buyer accepts a deal, we generate a one-time Shopify Price Rule + Discount
  Code for the exact negotiated amount. The buyer uses this code at checkout.
  This is simpler than Draft Orders and works with Shopify's native checkout flow.

One ShopifyAdapter instance per shop domain.
Registered in AdapterRegistry at startup (or after OAuth callback).

Usage:
    adapter = ShopifyAdapter(
        shop_domain  = "my-store.myshopify.com",
        access_token = "shpat_abc123...",
        merchant_id  = "merchant_001",
    )
    registry.register(adapter)
"""
from __future__ import annotations
import logging
import secrets
import string
from datetime import datetime, timezone, timedelta

from adapters.base import BaseAdapter, ProductNotFoundError, UserNotFoundError, OrderCreationError, NegotiationDisabledError
from adapters.shopify.client import ShopifyClient, ShopifyAPIError
from adapters.shopify.mapper import (
    shopify_product_to_internal,
    shopify_customer_to_internal,
    shopify_guest_user,
)
from schemas.internal import Product, UserContext
from core.config import settings

logger = logging.getLogger(__name__)

# Discount code prefix — makes negotiated codes easy to spot in Shopify dashboard
_CODE_PREFIX = "DEAL"
# Discount code validity window — buyer has 2 hours to use it
_CODE_VALIDITY_HOURS = 2


class ShopifyAdapter(BaseAdapter):
    """
    Shopify platform adapter.

    Args:
        shop_domain:      Full myshopify domain, e.g. 'my-store.myshopify.com'
        access_token:     Shopify Admin API access token (from OAuth or Private App)
        merchant_id:      Your internal merchant ID (for logging and config lookup)
        max_discount_pct: Default max discount % for all products (overridden per-product
                          by merchant control panel config stored in Redis).
    """

    def __init__(
        self,
        shop_domain:      str,
        access_token:     str,
        merchant_id:      str   = "default",
        max_discount_pct: float = None,
    ):
        self._shop_domain      = shop_domain
        self._merchant_id      = merchant_id
        self._max_discount_pct = max_discount_pct or settings.shopify_max_discount_pct
        self._client = ShopifyClient(
            shop_domain  = shop_domain,
            access_token = access_token,
            api_version  = settings.shopify_api_version,
        )

    @property
    def platform_name(self) -> str:
        # Each shop gets its own platform key: "shopify:my-store.myshopify.com"
        # This allows multiple shops to coexist in the same registry.
        return f"shopify:{self._shop_domain}"

    # ── BaseAdapter interface ─────────────────────────────────────────────────

    async def get_product(self, product_id: str) -> Product:
        """
        Fetch product from Shopify and map to internal Product.
        product_id must be the numeric Shopify product ID (as a string).
        """
        try:
            data = await self._client.get(f"/products/{product_id}.json")
        except ShopifyAPIError as exc:
            if exc.status == 404:
                raise ProductNotFoundError(product_id) from exc
            logger.error("Shopify get_product error: %s", exc)
            raise ProductNotFoundError(product_id) from exc

        shopify_product = data.get("product")
        if not shopify_product:
            raise ProductNotFoundError(product_id)

        # Look up per-product config from merchant settings (discount + negotiation_enabled + max_rounds)
        config       = await self._get_product_config(product_id)
        max_discount = config["max_discount_pct"]
        max_rounds   = config["max_rounds"]

        # Enforce negotiation_enabled BEFORE returning the product
        if not config["negotiation_enabled"]:
            logger.info(
                "ShopifyAdapter.get_product: negotiation disabled for product=%s merchant=%s",
                product_id, self._merchant_id,
            )
            raise NegotiationDisabledError(product_id)

        product = shopify_product_to_internal(
            shopify_product,
            max_discount_pct = max_discount,
            max_rounds       = max_rounds,
        )
        logger.debug(
            "ShopifyAdapter.get_product: %s → '%s' list=%.2f min=%.2f discount=%.0f%%",
            product_id, product.name, product.pricing.list_price,
            product.pricing.min_price, max_discount,
        )
        return product

    async def get_user(self, user_id: str) -> UserContext:
        """
        Fetch Shopify customer and map to internal UserContext.

        user_id can be:
          - A numeric Shopify customer ID → fetch from API
          - "guest" or any non-numeric string → return a guest UserContext
        """
        # Guests: Shopify doesn't have an API record for unauthenticated shoppers
        if not user_id.isdigit():
            logger.debug("ShopifyAdapter.get_user: non-numeric id=%s → guest", user_id)
            return shopify_guest_user(user_id)

        try:
            data = await self._client.get(f"/customers/{user_id}.json")
        except ShopifyAPIError as exc:
            if exc.status == 404:
                raise UserNotFoundError(user_id) from exc
            logger.error("Shopify get_user error: %s", exc)
            raise UserNotFoundError(user_id) from exc

        shopify_customer = data.get("customer")
        if not shopify_customer:
            raise UserNotFoundError(user_id)

        user = shopify_customer_to_internal(shopify_customer)
        logger.debug(
            "ShopifyAdapter.get_user: %s → '%s' tier=%s orders=%d",
            user_id, user.name, user.loyalty.tier.value, user.loyalty.total_purchases,
        )
        return user

    async def confirm_order(
        self,
        user:        UserContext,
        product:     Product,
        final_price: float,
        session_id:  str,
    ) -> str:
        """
        Create a one-time Shopify discount code for the negotiated price.

        Strategy:
          1. Calculate the exact discount amount (list_price - final_price)
          2. Create a Price Rule: fixed_amount discount, one-time use, 2-hour expiry
          3. Create a Discount Code under that rule
          4. Return the code to the buyer (they use it at Shopify checkout)

        The code is formatted as: DEAL-{SESSION_SHORT}-{RANDOM}
        e.g. DEAL-A1B2C3-XY7Z
        """
        list_price      = product.pricing.list_price
        discount_amount = round(list_price - final_price, 2)

        if discount_amount < 0:
            raise OrderCreationError(
                f"final_price {final_price:.2f} is above list_price {list_price:.2f}"
            )

        # Price floor check (belt-and-suspenders — engine already checked this)
        floor = product.pricing.absolute_min_price
        if final_price < floor:
            raise OrderCreationError(
                f"Price ${final_price:.2f} is below minimum ${floor:.2f}"
            )

        code = self._generate_code(session_id)
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=_CODE_VALIDITY_HOURS)).isoformat()

        try:
            # Step 1: Create Price Rule
            price_rule_body = {
                "price_rule": {
                    "title":              f"Negotiated Deal — Session {session_id[:8]}",
                    "target_type":        "line_item",
                    "target_selection":   "entitled",
                    "allocation_method":  "across",
                    "value_type":         "fixed_amount",
                    "value":              f"-{discount_amount:.2f}",  # Shopify uses negative
                    "customer_selection": "all",
                    "starts_at":          datetime.now(timezone.utc).isoformat(),
                    "ends_at":            expires_at,
                    "usage_limit":        1,    # One-time use only
                    "once_per_customer":  True,
                    # Restrict to the specific product variant
                    "entitled_product_ids": [int(product.metadata.get("shopify_product_id", 0))]
                        if product.metadata.get("shopify_product_id") else [],
                }
            }
            rule_response = await self._client.post("/price_rules.json", price_rule_body)
            price_rule_id = rule_response["price_rule"]["id"]

            # Step 2: Create Discount Code under this rule
            code_body = {
                "discount_code": {
                    "code": code,
                }
            }
            await self._client.post(
                f"/price_rules/{price_rule_id}/discount_codes.json",
                code_body,
            )

        except ShopifyAPIError as exc:
            logger.error(
                "ShopifyAdapter.confirm_order: failed to create discount code: %s", exc
            )
            raise OrderCreationError(f"Could not create discount code: {exc}") from exc

        logger.info(
            "ShopifyAdapter.confirm_order: code=%s product=%s price=%.2f discount=%.2f shop=%s",
            code, product.product_id, final_price, discount_amount, self._shop_domain,
        )
        return code

    async def health_check(self) -> bool:
        """Verify Shopify API connectivity."""
        try:
            await self._client.get("/shop.json")
            return True
        except Exception:
            return False

    # ── Shopify-specific extras ───────────────────────────────────────────────

    async def list_products(self, limit: int = 50) -> list[Product]:
        """
        Fetch up to `limit` products from the Shopify store.
        Used by the merchant control panel product listing.
        """
        try:
            data = await self._client.get("/products.json", limit=limit, status="active")
        except ShopifyAPIError as exc:
            logger.error("ShopifyAdapter.list_products: %s", exc)
            return []

        products = []
        max_discount = self._max_discount_pct
        for sp in data.get("products", []):
            try:
                products.append(shopify_product_to_internal(sp, max_discount_pct=max_discount))
            except Exception as exc:
                logger.warning("ShopifyAdapter: skipping product %s: %s", sp.get("id"), exc)
        return products

    @property
    def shop_domain(self) -> str:
        return self._shop_domain

    # ── Private helpers ───────────────────────────────────────────────────────

    def _generate_code(self, session_id: str) -> str:
        """
        Generate a unique, human-friendly discount code.
        Format: DEAL-{SESSION_PREFIX}-{RANDOM_SUFFIX}
        e.g.   DEAL-A1B2C3-XY7Z
        """
        alphabet    = string.ascii_uppercase + string.digits
        session_tag = session_id.replace("-", "")[:6].upper()
        random_tag  = "".join(secrets.choice(alphabet) for _ in range(6))
        return f"{_CODE_PREFIX}-{session_tag}-{random_tag}"

    async def _get_product_config(self, product_id: str) -> dict:
        """
        Load per-product negotiation config from Redis.
        Returns: { max_discount_pct, negotiation_enabled, max_rounds }
        Falls back to adapter-level defaults if not configured.

        Config key: merchant:config:{merchant_id}:product:{product_id}
        This is set by the merchant control panel.
        """
        defaults = {
            "max_discount_pct":    self._max_discount_pct,
            "negotiation_enabled": True,
            "max_rounds":          4,
        }
        try:
            from core.session_store import get_store
            import json
            store = get_store()
            if store._client is None:
                return defaults
            key = f"merchant:config:{self._merchant_id}:product:{product_id}"
            raw = await store._client.get(key)
            if raw:
                saved = json.loads(raw)
                defaults["max_discount_pct"]    = float(saved.get("max_discount_pct",    defaults["max_discount_pct"]))
                defaults["negotiation_enabled"] = bool(saved.get("negotiation_enabled",  defaults["negotiation_enabled"]))
                defaults["max_rounds"]           = int(saved.get("max_rounds",            defaults["max_rounds"]))
        except Exception:
            pass
        return defaults
