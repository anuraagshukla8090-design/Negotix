"""
Internal canonical schemas.

These are the ONLY types that flow through the negotiation engine.
Adapters are responsible for mapping platform-specific data → these types.
The engine never sees Shopify/WooCommerce/custom fields directly.
"""
from __future__ import annotations
import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field, model_validator


# ── Enums ─────────────────────────────────────────────────────────────────────

class NegotiationState(str, Enum):
    """Finite states of a single negotiation session."""
    GREETING    = "greeting"     # Session just started, no offer yet
    OFFER       = "offer"        # Buyer made first offer
    COUNTER     = "counter"      # Engine counter-offered
    ACCEPTED    = "accepted"     # Deal struck
    REJECTED    = "rejected"     # Hard no (buyer walked away or floor hit)
    EXPIRED     = "expired"      # Session TTL reached


class MessageRole(str, Enum):
    USER      = "user"
    ASSISTANT = "assistant"
    SYSTEM    = "system"


# ── Core Domain Models ────────────────────────────────────────────────────────

class LoyaltyTier(str, Enum):
    GUEST    = "guest"
    REGULAR  = "regular"
    SILVER   = "silver"
    GOLD     = "gold"
    VIP      = "vip"


class LoyaltyProfile(BaseModel):
    """
    Structured customer loyalty data.
    Provided to BOTH the pricing engine (for discount boosts) and the LLM
    (for tone/personalisation). Fields are intentionally explicit — no raw dicts.
    """
    tier:                   LoyaltyTier = LoyaltyTier.GUEST
    total_purchases:        int         = 0      # lifetime order count
    total_spent:            float       = 0.0    # lifetime $ spent
    days_since_last_purchase: int | None = None  # None = never purchased
    is_returning_customer:  bool        = False
    loyalty_points:         int         = 0      # redeemable points if platform supports

    @property
    def loyalty_discount_boost_pct(self) -> float:
        """
        Extra discount % the engine is allowed to offer on top of base rules.
        Returned as a float added to max_discount_pct during counter-offer calc.
        This is VALIDATED here, never set by the LLM.

        Tiers:
          GUEST / REGULAR →  0 % extra
          SILVER          →  2 % extra
          GOLD            →  4 % extra
          VIP             →  6 % extra
        Also adds 1% for every 5 past purchases, capped at 5% additional.
        """
        tier_boost = {
            LoyaltyTier.GUEST:   0.0,
            LoyaltyTier.REGULAR: 0.0,
            LoyaltyTier.SILVER:  2.0,
            LoyaltyTier.GOLD:    4.0,
            LoyaltyTier.VIP:     6.0,
        }[self.tier]

        purchase_boost = min((self.total_purchases // 5) * 1.0, 5.0)
        return tier_boost + purchase_boost

    @property
    def summary_for_llm(self) -> str:
        """
        Human-readable loyalty summary injected into the LLM system prompt.
        Tells Alex how to treat this customer — tone, acknowledgement, urgency.
        Never reveals internal pricing thresholds.
        """
        lines = []

        if self.tier == LoyaltyTier.GUEST or not self.is_returning_customer:
            lines.append("This is a new or guest customer. Be welcoming and helpful.")
        elif self.tier == LoyaltyTier.VIP:
            lines.append(
                f"This is a VIP customer ({self.total_purchases} purchases, "
                f"${self.total_spent:,.0f} lifetime spend). "
                "Treat them with extra warmth and appreciation. "
                "Acknowledge their loyalty if relevant."
            )
        elif self.tier == LoyaltyTier.GOLD:
            lines.append(
                f"This is a valued Gold customer ({self.total_purchases} purchases). "
                "They deserve a warm, personalized experience."
            )
        elif self.tier == LoyaltyTier.SILVER:
            lines.append(
                f"This is a returning Silver customer ({self.total_purchases} purchases). "
                "Acknowledge them as a valued repeat buyer."
            )
        else:
            lines.append(
                f"This is a returning customer with {self.total_purchases} past purchases. "
                "Be friendly and appreciative."
            )

        if self.days_since_last_purchase is not None:
            if self.days_since_last_purchase > 180:
                lines.append("They haven't shopped with us in a while — a warm welcome back is appropriate.")
            elif self.days_since_last_purchase < 30:
                lines.append("They shopped with us recently — acknowledge that if natural.")

        if self.loyalty_points > 0:
            lines.append(f"They have {self.loyalty_points} loyalty points available.")

        return " ".join(lines)


class UserContext(BaseModel):
    """User identity + loyalty data passed from the platform adapter."""
    user_id:    str
    platform:   str                          # e.g. "mock", "shopify", "woo"
    name:       str            = "Guest"
    loyalty:    LoyaltyProfile = Field(default_factory=LoyaltyProfile)
    metadata:   dict[str, Any] = Field(default_factory=dict)  # platform-specific extras


class PricingRules(BaseModel):
    """
    Source of truth for what the engine is allowed to offer.
    Always validated server-side; never mutated by the LLM.
    """
    list_price:         float              # Full retail price
    cost_price:         float              # Our cost / floor
    min_price:          float              # Absolute minimum we'll accept
    max_discount_pct:   float = 20.0       # Max % off list_price
    max_rounds:         int   = 4          # After this many rounds → final offer
    currency:           str   = "USD"

    @model_validator(mode="after")
    def validate_price_hierarchy(self) -> "PricingRules":
        if self.cost_price >= self.list_price:
            raise ValueError("cost_price must be less than list_price")
        if self.min_price < self.cost_price:
            raise ValueError("min_price cannot be below cost_price")
        if self.min_price > self.list_price:
            raise ValueError("min_price cannot exceed list_price")
        return self

    @property
    def absolute_min_price(self) -> float:
        """The higher of: cost_price floor OR max-discount floor."""
        discount_floor = self.list_price * (1 - self.max_discount_pct / 100)
        return max(self.min_price, discount_floor)

    @property
    def margin_at_min(self) -> float:
        """Margin % if we sell at min price – useful for logging."""
        return ((self.min_price - self.cost_price) / self.min_price) * 100


class Product(BaseModel):
    """Canonical product representation."""
    product_id:     str
    name:           str
    description:    str    = ""
    category:       str    = ""            # e.g. "shoes", "jackets"
    image_url:      str    = ""
    sku:            str    = ""
    inventory:      int    = 999
    pricing:        PricingRules
    metadata:       dict[str, Any] = Field(default_factory=dict)


class ChatMessage(BaseModel):
    """Single turn in the conversation history."""
    role:       MessageRole
    content:    str
    metadata:   dict[str, Any] = Field(default_factory=dict)  # e.g. price offered


# ── Session ───────────────────────────────────────────────────────────────────

class NegotiationSession(BaseModel):
    """
    Full state of one negotiation. Stored in Redis; rebuilt from JSON on each request.
    The engine updates this object; the session store persists it.
    """
    session_id:         str
    merchant_id:        str              = "default"  # Scopes session to a merchant tenant
    user:               UserContext
    product:            Product
    state:              NegotiationState = NegotiationState.GREETING
    current_price:      float            = 0.0   # Last validated offer on table
    round_count:        int              = 0      # How many counter-rounds have happened
    history:            list[ChatMessage] = Field(default_factory=list)
    deal_price:         float | None     = None  # Set only when state == ACCEPTED
    lowball_count:      int              = 0     # Insulting offers so far; 3 → session ends
    confirmation_code:  str | None       = None  # Set once the order is placed (idempotency)
    platform_metadata:  dict[str, Any]  = Field(default_factory=dict)

    def add_message(self, role: MessageRole, content: str, **meta: Any) -> None:
        self.history.append(ChatMessage(role=role, content=content, metadata=meta))

    @property
    def is_terminal(self) -> bool:
        return self.state in {
            NegotiationState.ACCEPTED,
            NegotiationState.REJECTED,
            NegotiationState.EXPIRED,
        }

    @property
    def history_for_llm(self) -> list[dict[str, str]]:
        """Return history in the {role, content} format expected by LLM APIs."""
        return [
            {"role": m.role.value, "content": m.content}
            for m in self.history
            if m.role != MessageRole.SYSTEM
        ]


# ── Analytics Foundation ──────────────────────────────────────────────────────

class NegotiationEvent(BaseModel):
    """
    Immutable record of a significant negotiation event.

    Not yet persisted — emitting these is Phase 3 work.
    The model is defined now so the schema is stable when persistence is added.
    Each completed negotiation turn should emit one event for analytics.

    Intended store: append-only Postgres table (or any time-series store).
    """
    event_id:       str             # UUID
    merchant_id:    str
    session_id:     str
    user_id:        str
    product_id:     str
    platform:       str
    event_type:     str             # "turn" | "accepted" | "rejected" | "confirmed" | "expired"
    state_after:    NegotiationState
    round_count:    int
    offered_price:  float | None    = None   # What buyer offered (None if no price in message)
    validated_price: float | None   = None   # What engine countered / accepted
    discount_pct:   float           = 0.0
    loyalty_tier:   str             = "guest"
    occurred_at:    datetime.datetime = Field(
        default_factory=datetime.datetime.utcnow
    )