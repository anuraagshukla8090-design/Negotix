"""
Shopify → internal schema mappers.

Pure functions: no I/O, no side effects, fully unit-testable.
All Shopify API response shapes are mapped here and nowhere else.

Shopify API reference:
  Products:  https://shopify.dev/docs/api/admin-rest/2024-01/resources/product
  Customers: https://shopify.dev/docs/api/admin-rest/2024-01/resources/customer
"""
from __future__ import annotations
import re
from typing import Any

from schemas.internal import (
    Product, PricingRules, UserContext, LoyaltyProfile, LoyaltyTier,
)


# ── Product mapping ───────────────────────────────────────────────────────────

def shopify_product_to_internal(
    shopify_product: dict[str, Any],
    *,
    max_discount_pct: float = 20.0,
    max_rounds:       int   = 4,
) -> Product:
    """
    Map a Shopify product API response to the internal Product schema.

    Pricing logic:
    - list_price  = compare_at_price (the "was" price) if set and > price, else price
    - min_price   = actual Shopify price (what the merchant normally charges)
    - cost_price  = 70% of min_price (conservative floor; update with real COGS later)

    Args:
        shopify_product:  Parsed JSON from GET /admin/api/{version}/products/{id}.json
        max_discount_pct: From merchant's control panel config (default 20%)
    """
    p = shopify_product

    # Use first variant for pricing (covers the common single-variant case)
    variants = p.get("variants") or []
    first_variant = variants[0] if variants else {}

    raw_price          = _parse_money(first_variant.get("price", "0"))
    raw_compare_at     = _parse_money(first_variant.get("compare_at_price") or "0")

    # list_price is "was" price if higher, else use selling price (no discount displayed)
    list_price = raw_compare_at if raw_compare_at > raw_price else raw_price
    min_price  = raw_price                          # Merchant normally sells at this
    cost_price = round(min_price * 0.70, 2)         # Conservative COGS estimate

    # Inventory: sum all variant quantities
    inventory = sum(
        int(v.get("inventory_quantity", 0) or 0)
        for v in variants
    )

    # Image: first image href
    images    = p.get("images") or []
    image_url = images[0]["src"] if images else ""

    # Description: strip HTML tags from body_html
    body_html   = p.get("body_html") or ""
    description = re.sub(r"<[^>]+>", " ", body_html).strip()
    description = re.sub(r"\s{2,}", " ", description)[:500]  # truncate

    return Product(
        product_id  = str(p["id"]),
        name        = p.get("title", "Unknown Product"),
        description = description,
        category    = _extract_category(p),
        image_url   = image_url,
        sku         = first_variant.get("sku", ""),
        inventory   = max(0, inventory),
        pricing     = PricingRules(
            list_price        = list_price,
            cost_price        = cost_price,
            min_price         = min_price,
            max_discount_pct  = max_discount_pct,
            max_rounds        = max_rounds,
            currency          = _extract_currency(first_variant),
        ),
        metadata = {
            "shopify_product_id": str(p["id"]),
            "shopify_handle":     p.get("handle", ""),
            "vendor":             p.get("vendor", ""),
            "product_type":       p.get("product_type", ""),
            "variant_id":         str(first_variant.get("id", "")),
        },
    )


# ── Customer mapping ──────────────────────────────────────────────────────────

def shopify_customer_to_internal(
    shopify_customer: dict[str, Any],
) -> UserContext:
    """
    Map a Shopify customer API response to internal UserContext + LoyaltyProfile.

    Tier assignment based on orders_count:
        0           → GUEST
        1 – 4       → REGULAR
        5 – 14      → SILVER
        15 – 29     → GOLD
        30+         → VIP

    Shopify gives us orders_count and total_spent directly — no extra API calls needed.
    """
    c = shopify_customer

    orders_count = int(c.get("orders_count", 0) or 0)
    total_spent  = _parse_money(c.get("total_spent", "0") or "0")

    tier = _customer_tier(orders_count)

    # Estimate days since last purchase from last_order_date
    days_since: int | None = None
    last_order_date = c.get("last_order_date")  # ISO string or None
    if last_order_date:
        from datetime import datetime, timezone
        try:
            last_dt = datetime.fromisoformat(last_order_date.replace("Z", "+00:00"))
            now     = datetime.now(timezone.utc)
            days_since = (now - last_dt).days
        except ValueError:
            pass

    first_name = c.get("first_name") or ""
    last_name  = c.get("last_name") or ""
    name = f"{first_name} {last_name}".strip() or c.get("email", "Guest")

    return UserContext(
        user_id  = str(c["id"]),
        platform = "shopify",
        name     = name,
        loyalty  = LoyaltyProfile(
            tier                    = tier,
            total_purchases         = orders_count,
            total_spent             = total_spent,
            days_since_last_purchase = days_since,
        ),
        metadata = {
            "shopify_customer_id": str(c["id"]),
            "email":               c.get("email", ""),
            "shopify_tags":        c.get("tags", ""),
        },
    )


def shopify_guest_user(customer_id: str) -> UserContext:
    """Return a minimal guest UserContext when customer is not logged in."""
    return UserContext(
        user_id  = customer_id,
        platform = "shopify",
        name     = "Guest",
    )


# ── Private helpers ───────────────────────────────────────────────────────────

def _parse_money(value: str | float | None) -> float:
    """Parse Shopify money string ('19.99') or float to float. Returns 0.0 on failure."""
    if value is None:
        return 0.0
    try:
        return float(str(value).replace(",", ""))
    except (ValueError, TypeError):
        return 0.0


def _extract_category(product: dict[str, Any]) -> str:
    """Best-effort category: product_type, then first collection tag, then ''."""
    if product.get("product_type"):
        return product["product_type"].lower()
    tags = product.get("tags", "")
    if tags:
        return tags.split(",")[0].strip().lower()
    return ""


def _extract_currency(variant: dict[str, Any]) -> str:
    """Shopify REST doesn't include currency on variants; default to USD."""
    return variant.get("currency", "USD")


def _customer_tier(orders_count: int) -> LoyaltyTier:
    if orders_count == 0:
        return LoyaltyTier.GUEST
    if orders_count < 5:
        return LoyaltyTier.REGULAR
    if orders_count < 15:
        return LoyaltyTier.SILVER
    if orders_count < 30:
        return LoyaltyTier.GOLD
    return LoyaltyTier.VIP
