"""
Mock product and user database — fashion catalog with realistic pricing.

Pricing strategy per category:
- Shoes:   ~50% margin, max 15% discount (premium positioning)
- Jackets: ~45% margin, max 20% discount (seasonal flexibility)
- Bags:    ~60% margin, max 18% discount (luxury feel)
"""
from __future__ import annotations
from schemas.internal import (
    Product, PricingRules, UserContext, LoyaltyProfile, LoyaltyTier
)

# ── Products ──────────────────────────────────────────────────────────────────

PRODUCTS: dict[str, Product] = {
    "SHOE-001": Product(
        product_id  = "SHOE-001",
        name        = "AeroStep Runner Pro",
        description = "Lightweight performance running shoes with memory foam insole and breathable mesh upper. Available in sizes 6-13.",
        category    = "shoes",
        image_url   = "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600",
        sku         = "AS-RUN-PRO-001",
        inventory   = 24,
        pricing     = PricingRules(
            list_price       = 189.99,
            cost_price       = 72.00,
            min_price        = 110.00,
            max_discount_pct = 15.0,
            max_rounds       = 4,
            currency         = "USD",
        ),
        metadata    = {"brand": "AeroStep", "material": "mesh + rubber"},
    ),

    "SHOE-002": Product(
        product_id  = "SHOE-002",
        name        = "UrbanWalk Chelsea Boot",
        description = "Classic leather Chelsea boots with elastic side panels. Handcrafted in Portugal. Water-resistant finish.",
        category    = "shoes",
        image_url   = "https://images.unsplash.com/photo-1638247025967-b4e38f787b76?w=600",
        sku         = "UW-CHEL-002",
        inventory   = 11,
        pricing     = PricingRules(
            list_price       = 249.99,
            cost_price       = 98.00,
            min_price        = 149.00,
            max_discount_pct = 15.0,
            max_rounds       = 3,
            currency         = "USD",
        ),
        metadata    = {"brand": "UrbanWalk", "material": "full-grain leather"},
    ),

    "JACK-001": Product(
        product_id  = "JACK-001",
        name        = "NordPeak Puffer Jacket",
        description = "Sustainable down-alternative puffer jacket. 100% recycled shell. Packable into its own pocket. Rated to -15°C.",
        category    = "jackets",
        image_url   = "https://images.unsplash.com/photo-1539533018447-63fcce2678e3?w=600",
        sku         = "NP-PUFF-001",
        inventory   = 38,
        pricing     = PricingRules(
            list_price       = 299.00,
            cost_price       = 105.00,
            min_price        = 175.00,
            max_discount_pct = 20.0,
            max_rounds       = 4,
            currency         = "USD",
        ),
        metadata    = {"brand": "NordPeak", "material": "recycled polyester"},
    ),

    "JACK-002": Product(
        product_id  = "JACK-002",
        name        = "Moto Classic Leather Jacket",
        description = "Genuine lambskin motorcycle jacket with YKK zippers and quilted lining. A timeless wardrobe staple.",
        category    = "jackets",
        image_url   = "https://images.unsplash.com/photo-1551028719-00167b16eac5?w=600",
        sku         = "MC-LEATH-002",
        inventory   = 7,
        pricing     = PricingRules(
            list_price       = 449.00,
            cost_price       = 175.00,
            min_price        = 299.00,
            max_discount_pct = 18.0,
            max_rounds       = 3,
            currency         = "USD",
        ),
        metadata    = {"brand": "MotoClassic", "material": "lambskin leather"},
    ),

    "BAG-001": Product(
        product_id  = "BAG-001",
        name        = "Atelier Tote — Canvas & Leather",
        description = "Hand-stitched canvas tote with full-grain leather handles and brass hardware. Fits 15\" laptop. Interior zip pocket.",
        category    = "bags",
        image_url   = "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?w=600",
        sku         = "AT-TOTE-001",
        inventory   = 52,
        pricing     = PricingRules(
            list_price       = 179.00,
            cost_price       = 52.00,
            min_price        = 99.00,
            max_discount_pct = 18.0,
            max_rounds       = 4,
            currency         = "USD",
        ),
        metadata    = {"brand": "Atelier", "material": "canvas + leather"},
    ),

    "BAG-002": Product(
        product_id  = "BAG-002",
        name        = "LuxLine Crossbody — Vegan Leather",
        description = "Minimalist vegan leather crossbody with magnetic closure and adjustable strap. Fits phone, wallet, and essentials.",
        category    = "bags",
        image_url   = "https://images.unsplash.com/photo-1594938298603-c8148c4b1f7e?w=600",
        sku         = "LL-CROSS-002",
        inventory   = 29,
        pricing     = PricingRules(
            list_price       = 129.00,
            cost_price       = 38.00,
            min_price        = 72.00,
            max_discount_pct = 18.0,
            max_rounds       = 4,
            currency         = "USD",
        ),
        metadata    = {"brand": "LuxLine", "material": "vegan leather"},
    ),
}

# ── Users with rich loyalty profiles ─────────────────────────────────────────
# Each user has a fully populated LoyaltyProfile that is passed to:
#   1. PricingValidator  → adjusts effective price floor (loyalty discount boost)
#   2. LLM system prompt → adjusts tone, warmth, acknowledgements
#
# loyalty_discount_boost_pct is computed automatically from tier + purchase count:
#   GUEST/REGULAR = 0%,  SILVER = 2%,  GOLD = 4%,  VIP = 6%
#   + 1% per 5 purchases (capped at 5% extra)

USERS: dict[str, UserContext] = {

    # ── Guest / new customer — no loyalty history ──────────────────────────
    "GUEST": UserContext(
        user_id  = "GUEST",
        platform = "mock",
        name     = "Guest",
        loyalty  = LoyaltyProfile(
            tier                     = LoyaltyTier.GUEST,
            total_purchases          = 0,
            total_spent              = 0.0,
            days_since_last_purchase = None,
            is_returning_customer    = False,
            loyalty_points           = 0,
        ),
        # loyalty_discount_boost_pct → 0%  (no floor adjustment)
    ),

    # ── Regular customer — a few purchases ────────────────────────────────
    "USR-001": UserContext(
        user_id  = "USR-001",
        platform = "mock",
        name     = "Jordan Smith",
        loyalty  = LoyaltyProfile(
            tier                     = LoyaltyTier.REGULAR,
            total_purchases          = 3,
            total_spent              = 412.50,
            days_since_last_purchase = 45,
            is_returning_customer    = True,
            loyalty_points           = 125,
        ),
        # loyalty_discount_boost_pct → 0% tier + 0% purchase = 0%
    ),

    # ── Silver customer — moderate purchase history ────────────────────────
    "USR-002": UserContext(
        user_id  = "USR-002",
        platform = "mock",
        name     = "Priya Nair",
        loyalty  = LoyaltyProfile(
            tier                     = LoyaltyTier.SILVER,
            total_purchases          = 8,
            total_spent              = 1_240.00,
            days_since_last_purchase = 22,
            is_returning_customer    = True,
            loyalty_points           = 380,
        ),
        # loyalty_discount_boost_pct → 2% tier + 1% (8//5=1) purchase = 3%
    ),

    # ── Gold customer — strong history, recent purchase ────────────────────
    "USR-003": UserContext(
        user_id  = "USR-003",
        platform = "mock",
        name     = "Marcus Webb",
        loyalty  = LoyaltyProfile(
            tier                     = LoyaltyTier.GOLD,
            total_purchases          = 17,
            total_spent              = 3_890.75,
            days_since_last_purchase = 12,
            is_returning_customer    = True,
            loyalty_points           = 1_100,
        ),
        # loyalty_discount_boost_pct → 4% tier + 3% (17//5=3) purchase = 7%
        # (capped at 5% purchase bonus, so effectively 4+3=7%)
    ),

    # ── VIP customer — top tier, very high LTV ────────────────────────────
    "USR-004": UserContext(
        user_id  = "USR-004",
        platform = "mock",
        name     = "Aisha Okonkwo",
        loyalty  = LoyaltyProfile(
            tier                     = LoyaltyTier.VIP,
            total_purchases          = 34,
            total_spent              = 12_450.00,
            days_since_last_purchase = 8,
            is_returning_customer    = True,
            loyalty_points           = 4_200,
        ),
        # loyalty_discount_boost_pct → 6% tier + 5% (capped) purchase = 11%
    ),

    # ── Lapsed customer — was Gold, hasn't bought in 7 months ─────────────
    "USR-005": UserContext(
        user_id  = "USR-005",
        platform = "mock",
        name     = "Tom Eriksson",
        loyalty  = LoyaltyProfile(
            tier                     = LoyaltyTier.GOLD,
            total_purchases          = 11,
            total_spent              = 2_100.00,
            days_since_last_purchase = 210,    # lapsed — engine prompt notes this
            is_returning_customer    = True,
            loyalty_points           = 650,
        ),
        # loyalty_discount_boost_pct → 4% tier + 2% (11//5=2) purchase = 6%
        # LLM will also be told to give a "welcome back" tone
    ),
}