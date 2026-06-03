"""
Public API request/response schemas.
These are what clients send and receive; they are translated to/from internal schemas.
"""
from __future__ import annotations
from typing import Any
from pydantic import BaseModel, Field
from .internal import NegotiationState


# ── Requests ──────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """Payload for POST /chat"""
    session_id:  str | None = None        # None → start new session
    user_id:     str
    product_id:  str
    platform:    str        = "mock"
    message:     str        = Field(..., min_length=1, max_length=1000)


class ConfirmDealRequest(BaseModel):
    """Payload for POST /confirm-deal"""
    session_id:  str
    user_id:     str


# ── Responses ─────────────────────────────────────────────────────────────────

class PriceInfo(BaseModel):
    list_price:         float
    current_offer:      float
    discount_pct:       float
    currency:           str = "USD"


class LoyaltyInfo(BaseModel):
    """Loyalty snapshot returned to frontend for display purposes."""
    tier:               str
    total_purchases:    int
    total_spent:        float
    loyalty_points:     int
    discount_boost_pct: float   # extra discount % unlocked (for display only)


class ChatResponse(BaseModel):
    """Response from POST /chat"""
    session_id:         str
    reply:              str                      # LLM-generated, human-facing message
    state:              NegotiationState
    price_info:         PriceInfo
    loyalty_info:       LoyaltyInfo | None = None
    is_terminal:        bool
    round_count:        int
    metadata:           dict[str, Any] = Field(default_factory=dict)


class DealConfirmation(BaseModel):
    """Response from POST /confirm-deal"""
    session_id:         str
    product_id:         str
    product_name:       str
    original_price:     float
    deal_price:         float
    discount_pct:       float
    currency:           str
    confirmation_code:  str                      # Platform-generated order ref
    message:            str


class ErrorResponse(BaseModel):
    detail:  str
    code:    str  = "error"