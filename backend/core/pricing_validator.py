"""
Pricing Validator — the single source of truth for all price decisions.

Rules:
1. The engine NEVER accepts a price from the LLM directly.
2. Every price decision goes through validate_offer() before being committed.
3. compute_counter_offer() generates the next price deterministically.
4. loyalty_boost_pct comes from LoyaltyProfile (validated there) — never from LLM.
5. effective_floor() is the ONE place the (loyalty-adjusted) floor is computed.
   validate_offer, compute_counter_offer, /confirm-deal and the adapters all
   call it, so they can never disagree about what the lowest legal price is.

The LLM only receives the APPROVED price AFTER validation, to include in its reply.
"""
from __future__ import annotations
import logging
import math
import re
from dataclasses import dataclass

from enum import Enum

from schemas.internal import PricingRules

logger = logging.getLogger(__name__)


class OfferVerdict(str, Enum):
    ACCEPT          = "accept"          # At or above our min → deal
    COUNTER         = "counter"         # Reasonable but too low → counter-offer
    REJECT_HARD     = "reject_hard"     # So low it's offensive → hard no
    ALREADY_BEST    = "already_best"    # Rounds exhausted → this IS the best price
    ABOVE_LIST      = "above_list"      # Buyer offered more than list (accept immediately)


@dataclass
class ValidationResult:
    verdict:         OfferVerdict
    validated_price: float              # Always a safe, rule-checked price
    discount_pct:    float
    message_hint:    str                # Passed to LLM as context (not shown to user)
    loyalty_applied: bool = False       # Whether loyalty boost changed the outcome
    floor:           float = 0.0        # Effective floor used (for dev-mode tracing only)


# ── Floor ─────────────────────────────────────────────────────────────────────

# Loyalty can never push the total discount past this, whatever the tier.
_MAX_TOTAL_DISCOUNT_PCT = 45.0
# Loyalty can never push the price below cost + this margin.
_MIN_MARGIN_OVER_COST   = 1.05


def effective_floor(rules: PricingRules, loyalty_boost_pct: float = 0.0) -> tuple[float, bool]:
    """
    The lowest price the engine may ever agree to for this buyer.

    Returns (floor, loyalty_applied).

    - Without loyalty: rules.absolute_min_price (max of min_price and max-discount floor).
    - With loyalty: the max-discount floor is relaxed by loyalty_boost_pct, but the
      result is still bounded by three hard guardrails:
        * merchant's explicit min_price ("absolute minimum we'll accept")
        * cost_price + 5% (never sell at a loss because of loyalty)
        * a 45% total-discount cap
      Loyalty can only LOWER the floor, never raise it.
    """
    base_floor = rules.absolute_min_price
    if loyalty_boost_pct <= 0:
        return base_floor, False

    boosted_max_disc = min(rules.max_discount_pct + loyalty_boost_pct, _MAX_TOTAL_DISCOUNT_PCT)
    discount_floor   = rules.list_price * (1 - boosted_max_disc / 100)
    loyalty_floor    = max(
        discount_floor,
        rules.cost_price * _MIN_MARGIN_OVER_COST,
        rules.min_price,
    )
    floor = min(base_floor, loyalty_floor)
    return floor, floor < base_floor


# ── Offer validation ──────────────────────────────────────────────────────────

def validate_offer(
    offered_price:      float,
    rules:              PricingRules,
    round_count:        int,
    loyalty_boost_pct:  float = 0.0,
    current_ask:        float | None = None,
) -> ValidationResult:
    """
    Evaluate a buyer's offered price against pricing rules.

    current_ask:
        The price the seller currently has on the table (defaults to list price).
        Used to guarantee two buyer-facing invariants:
          * the seller's ask never goes UP between rounds
          * a buyer is never charged more than a price we already offered them

    Decision order (first match wins):
        1. offer >= list price              → ABOVE_LIST (sell at list)
        2. offer >= floor                   → ACCEPT     (at min(offer, current_ask))
        3. rounds exhausted                 → ALREADY_BEST (final offer = floor)
        4. offer >= 60% of floor            → COUNTER
        5. otherwise                        → REJECT_HARD (hold current ask)

    Note: ACCEPT is checked BEFORE the round limit. Otherwise a buyer who makes a
    perfectly acceptable offer in the final round would be told "our best price
    is <floor>" — a price LOWER than they offered. That's lost revenue.
    """
    ask = rules.list_price if current_ask is None else min(current_ask, rules.list_price)
    floor, loyalty_applied = effective_floor(rules, loyalty_boost_pct)

    # 1. Buyer offers list price or more
    if offered_price >= rules.list_price:
        return ValidationResult(
            verdict          = OfferVerdict.ABOVE_LIST,
            validated_price  = ask,
            discount_pct     = _discount_pct(ask, rules.list_price),
            loyalty_applied  = False,
            floor            = floor,
            message_hint     = (
                f"Buyer offered full price or above. Accept graciously at ${ask:.2f}."
            ),
        )

    # 2. Offer at or above our (loyalty-adjusted) floor → deal
    if offered_price >= floor:
        price = round(min(offered_price, ask), 2)
        disc  = _discount_pct(price, rules.list_price)
        return ValidationResult(
            verdict          = OfferVerdict.ACCEPT,
            validated_price  = price,
            discount_pct     = disc,
            loyalty_applied  = loyalty_applied,
            floor            = floor,
            message_hint     = (
                f"Offer meets our minimum. Accept the deal at ${price:.2f}."
                + (" Acknowledge their loyalty briefly." if loyalty_applied else "")
            ),
        )

    # 3. Rounds exhausted → state our final price
    if round_count >= rules.max_rounds:
        final = _round_up_price(floor)
        disc  = _discount_pct(final, rules.list_price)
        return ValidationResult(
            verdict          = OfferVerdict.ALREADY_BEST,
            validated_price  = final,
            discount_pct     = disc,
            loyalty_applied  = loyalty_applied,
            floor            = floor,
            message_hint     = (
                f"Maximum negotiation rounds reached. "
                f"Communicate that ${final:.2f} is our absolute best price."
                + (" You may mention this is a special loyalty price." if loyalty_applied else "")
            ),
        )

    # 4. Below floor but not insulting (>= 60% of floor) → counter
    insult_threshold = floor * 0.60
    if offered_price >= insult_threshold:
        counter = compute_counter_offer(
            offered_price, rules, round_count, loyalty_boost_pct, current_ask=ask,
        )
        disc = _discount_pct(counter, rules.list_price)
        return ValidationResult(
            verdict          = OfferVerdict.COUNTER,
            validated_price  = counter,
            discount_pct     = disc,
            loyalty_applied  = loyalty_applied,
            floor            = floor,
            message_hint     = (
                f"Offer too low. Counter with ${counter:.2f} "
                f"({disc:.1f}% off list). Be friendly but firm."
                + (" This price reflects their loyalty with us." if loyalty_applied else "")
            ),
        )

    # 5. Insultingly low → decline, but keep the price we already offered.
    #    (Snapping back to list price would punish the buyer for one bad offer
    #     and make the seller look inconsistent.)
    return ValidationResult(
        verdict          = OfferVerdict.REJECT_HARD,
        validated_price  = ask,
        discount_pct     = _discount_pct(ask, rules.list_price),
        loyalty_applied  = False,
        floor            = floor,
        message_hint     = (
            f"Offer of ${offered_price:.2f} is far too low. Politely decline and "
            f"restate that the current price is ${ask:.2f}."
        ),
    )


def compute_counter_offer(
    buyer_offer:       float,
    rules:             PricingRules,
    round_count:       int,
    loyalty_boost_pct: float = 0.0,
    current_ask:       float | None = None,
) -> float:
    """
    Deterministic counter-offer: meet somewhere between list price and buyer's offer,
    but never below the (loyalty-adjusted) floor and never ABOVE the current ask.

    Strategy: concession rate increases each round (engine gets more generous over time).
    Loyal customers get a slightly faster concession curve AND a lower floor.

    Round concession rates (base):
      Round 0: 20% of gap given up
      Round 1: 35%
      Round 2: 55%
      Round 3: 75%

    Loyalty adds up to +5% concession rate per round (so VIPs get slightly faster deals).
    """
    floor, _ = effective_floor(rules, loyalty_boost_pct)
    ask      = rules.list_price if current_ask is None else min(current_ask, rules.list_price)

    gap = rules.list_price - buyer_offer

    base_rates = [0.20, 0.35, 0.55, 0.75]
    base_rate  = base_rates[min(round_count, len(base_rates) - 1)]

    loyalty_rate_bonus = min(loyalty_boost_pct * 0.005, 0.05)
    rate = min(base_rate + loyalty_rate_bonus, 0.80)

    counter = rules.list_price - (gap * rate)
    # Monotonic: the seller's ask never goes back up. Without this, a buyer who
    # RAISES their offer can receive a HIGHER counter than last round.
    counter = min(counter, ask)
    counter = max(counter, floor)

    # Round to a friendly price, then re-enforce both bounds:
    # never below the floor, never above the current ask.
    counter = _round_price(counter)
    counter = max(counter, _round_up_price(floor))
    counter = min(counter, ask)
    return round(counter, 2)


# ── Price extraction ──────────────────────────────────────────────────────────

_NUM = r"\d{1,7}(?:\.\d{1,2})?"

_INTENT_KEYWORDS = re.compile(
    r"\b(offer|pay|take|accept|give|spend|budget|bid|settle|"
    r"willing|how\s+about|what\s+about|looking\s+at|would\s+do|"
    r"could\s+do|deal\s+at|go\s+for|try|propose)\b",
    re.IGNORECASE,
)

# Words immediately BEFORE a number that mean "this is not a price".
# e.g. "size 12", "qty: 3", "order #4521", "UK 9", "model 300"
_PRE_NON_PRICE = re.compile(
    r"\b(size|sz|qty|quantity|order|model|number|uk|eu|waist|inseam)\s*[:#]?\s*$|#\s*$",
    re.IGNORECASE,
)

# Words immediately AFTER a number that mean "this is a quantity / measurement".
_POST_NON_PRICE = re.compile(
    r"^\s*(?:(?:inch(?:es)?|cm|mm|kg|lbs?|oz|pairs?|"
    r"years?|yrs?|months?|days?|hours?|hrs?|weeks?|minutes?|mins?|"
    r"pieces?|items?|units?|packs?|percent|times)\b|%)",
    re.IGNORECASE,
)

_YEAR_RE = re.compile(r"^(19|20)\d{2}$")

_PRICE_MIN = 5.0
_PRICE_MAX = 10_000_000.0

# How far (chars) a number may be from an intent keyword to be "anchored" by it.
_KEYWORD_WINDOW = 60


@dataclass
class _Candidate:
    value:      float
    start:      int
    end:        int
    has_dollar: bool


def extract_price_from_message(message: str) -> float | None:
    """
    Context-aware price extraction from a buyer's message.
    Returns the most plausible offered price, or None if no price is found.

    1. Tokenise every number and drop ones that are clearly NOT prices:
       out of range (< $5), preceded by "size/qty/order #/UK…", or followed by
       a unit ("inches", "pairs", "years", "%"…). A "$" always wins: "$12" stays.
    2. Keyword-anchored (highest confidence): numbers near an intent word
       ("offer", "pay", "how about", "take"…). The number CLOSEST to a keyword
       wins, with numbers AFTER the keyword preferred:
         "I paid 300 last time, would you take 150?"  → 150
         "I wear size 12, would you take 80?"          → 80
    3. Currency-anchored: first "$<n>" in the message.
    4. Bare-number fallback: first remaining number that isn't a year.
    """
    cleaned = re.sub(r"[£€¥₹]", "$", message)
    cleaned = re.sub(r"(\d),(\d{3})", r"\1\2", cleaned)   # "$1,500" → "$1500"

    candidates = _tokenise_numbers(cleaned)
    if not candidates:
        return None

    # ── Pass 1: keyword-anchored (closest to a keyword wins) ────────────────
    best: tuple[float, int] | None = None   # (score, index)
    for kw in _INTENT_KEYWORDS.finditer(cleaned):
        for i, c in enumerate(candidates):
            if c.start >= kw.end():                       # number after keyword
                dist = c.start - kw.end()
            elif c.end <= kw.start():                     # number before keyword
                dist = (kw.start() - c.end) * 2           # penalise "before"
            else:
                continue
            if dist > _KEYWORD_WINDOW:
                continue
            score = dist - (5 if c.has_dollar else 0)
            if best is None or score < best[0]:
                best = (score, i)
    if best is not None:
        return candidates[best[1]].value

    # ── Pass 2: currency-anchored ───────────────────────────────────────────
    for c in candidates:
        if c.has_dollar:
            return c.value

    # ── Pass 3: bare-number fallback (skip years) ───────────────────────────
    for c in candidates:
        if not _YEAR_RE.match(f"{c.value:g}"):
            return c.value

    return None


def _tokenise_numbers(text: str) -> list[_Candidate]:
    out: list[_Candidate] = []
    for m in re.finditer(rf"(\$\s*)?\b({_NUM})\b", text):
        value      = float(m.group(2))
        has_dollar = m.group(1) is not None
        start, end = m.start(2), m.end(2)

        if not (_PRICE_MIN <= value <= _PRICE_MAX):
            continue
        if not has_dollar:
            before = text[max(0, start - 15):start]
            after  = text[end:end + 15]
            if _PRE_NON_PRICE.search(before) or _POST_NON_PRICE.match(after):
                continue
        out.append(_Candidate(value, start, end, has_dollar))
    return out


# ── Helpers ───────────────────────────────────────────────────────────────────

def _discount_pct(price: float, list_price: float) -> float:
    if list_price <= 0:
        return 0.0
    return round(((list_price - price) / list_price) * 100, 2)


def _round_price(price: float) -> float:
    """Round to nearest $0.05 for human-friendly prices."""
    return round(math.floor(price / 0.05 + 0.5) * 0.05, 2)


def _round_up_price(price: float) -> float:
    """Round UP to the next $0.05 — used for floors so rounding never undercuts them."""
    return round(math.ceil(round(price / 0.05, 6)) * 0.05, 2)
