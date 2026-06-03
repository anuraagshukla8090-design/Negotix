"""
Pricing Validator — the single source of truth for all price decisions.

Rules:
1. The engine NEVER accepts a price from the LLM directly.
2. Every price decision goes through validate_offer() before being committed.
3. compute_counter_offer() generates the next price deterministically.
4. loyalty_boost_pct comes from LoyaltyProfile (validated there) — never from LLM.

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


def validate_offer(
    offered_price:      float,
    rules:              PricingRules,
    round_count:        int,
    loyalty_boost_pct:  float = 0.0,
) -> ValidationResult:
    """
    Evaluate a buyer's offered price against pricing rules.

    loyalty_boost_pct:
        Extra discount % unlocked by customer loyalty tier/purchase history.
        Sourced from LoyaltyProfile.loyalty_discount_boost_pct — validated there,
        NEVER set or influenced by the LLM.

    How loyalty affects pricing:
        - Boosts the maximum allowed discount (more room to negotiate)
        - Lowers the effective price floor for loyal customers
        - Hard floor: never below cost_price + 5% (to preserve minimum margin)
        - Loyalty can only LOWER the floor, never raise it
    """
    base_floor = rules.absolute_min_price

    # Compute loyalty-adjusted floor
    if loyalty_boost_pct > 0:
        boosted_max_disc  = min(rules.max_discount_pct + loyalty_boost_pct, 45.0)
        discount_floor    = rules.list_price * (1 - boosted_max_disc / 100)
        hard_cost_floor   = rules.cost_price * 1.05   # never below cost + 5%
        loyalty_floor     = max(discount_floor, hard_cost_floor)
        floor             = min(base_floor, loyalty_floor)   # loyalty can only lower
        loyalty_applied   = floor < base_floor
    else:
        floor           = base_floor
        loyalty_applied = False

    # Edge: buyer offers more than list price
    if offered_price >= rules.list_price:
        return ValidationResult(
            verdict          = OfferVerdict.ABOVE_LIST,
            validated_price  = rules.list_price,
            discount_pct     = 0.0,
            loyalty_applied  = False,
            message_hint     = "Buyer offered full price or above. Accept graciously.",
        )

    # Edge: rounds exhausted → no more negotiation
    if round_count >= rules.max_rounds:
        disc = _discount_pct(floor, rules.list_price)
        return ValidationResult(
            verdict          = OfferVerdict.ALREADY_BEST,
            validated_price  = floor,
            discount_pct     = disc,
            loyalty_applied  = loyalty_applied,
            message_hint     = (
                f"Maximum negotiation rounds reached. "
                f"Communicate that ${floor:.2f} is our absolute best price."
                + (" You may mention this is a special loyalty price." if loyalty_applied else "")
            ),
        )

    # Offer at or above our (loyalty-adjusted) floor → accept
    if offered_price >= floor:
        disc = _discount_pct(offered_price, rules.list_price)
        return ValidationResult(
            verdict          = OfferVerdict.ACCEPT,
            validated_price  = round(offered_price, 2),
            discount_pct     = disc,
            loyalty_applied  = loyalty_applied,
            message_hint     = (
                f"Offer of ${offered_price:.2f} meets our minimum. Accept the deal."
                + (" Acknowledge their loyalty briefly." if loyalty_applied else "")
            ),
        )

    # Offer is below floor but not insulting (within 40% of floor)
    insult_threshold = floor * 0.60
    if offered_price >= insult_threshold:
        counter = compute_counter_offer(
            offered_price, rules, round_count, loyalty_boost_pct
        )
        disc = _discount_pct(counter, rules.list_price)
        return ValidationResult(
            verdict          = OfferVerdict.COUNTER,
            validated_price  = counter,
            discount_pct     = disc,
            loyalty_applied  = loyalty_applied,
            message_hint     = (
                f"Offer too low. Counter with ${counter:.2f} "
                f"({disc:.1f}% off list). Be friendly but firm."
                + (" This price reflects their loyalty with us." if loyalty_applied else "")
            ),
        )

    # Offer is insultingly low
    return ValidationResult(
        verdict          = OfferVerdict.REJECT_HARD,
        validated_price  = rules.list_price,   # Reset to list price
        discount_pct     = 0.0,
        loyalty_applied  = False,
        message_hint     = (
            f"Offer of ${offered_price:.2f} is far below our cost. "
            "Politely decline and restate the list price."
        ),
    )


def compute_counter_offer(
    buyer_offer:       float,
    rules:             PricingRules,
    round_count:       int,
    loyalty_boost_pct: float = 0.0,
) -> float:
    """
    Deterministic counter-offer: meet somewhere between current ask and buyer's offer,
    but never below the (loyalty-adjusted) floor.

    Strategy: concession rate increases each round (engine gets more generous over time).
    Loyal customers get a slightly faster concession curve AND a lower floor.

    Round concession rates (base):
      Round 0: 20% of gap given up
      Round 1: 35%
      Round 2: 55%
      Round 3: 75%

    Loyalty adds up to +5% concession rate per round (so VIPs get slightly faster deals).
    """
    # Compute loyalty-adjusted floor (same logic as validate_offer)
    if loyalty_boost_pct > 0:
        boosted_max_disc = min(rules.max_discount_pct + loyalty_boost_pct, 45.0)
        discount_floor   = rules.list_price * (1 - boosted_max_disc / 100)
        hard_cost_floor  = rules.cost_price * 1.05
        loyalty_floor    = max(discount_floor, hard_cost_floor)
        floor            = min(rules.absolute_min_price, loyalty_floor)
    else:
        floor = rules.absolute_min_price

    current_ask = rules.list_price
    gap         = current_ask - buyer_offer

    # Base concession rates
    base_rates = [0.20, 0.35, 0.55, 0.75]
    base_rate  = base_rates[min(round_count, len(base_rates) - 1)]

    # Loyalty adds a small speed bonus (max +5% per round)
    loyalty_rate_bonus = min(loyalty_boost_pct * 0.005, 0.05)
    rate = min(base_rate + loyalty_rate_bonus, 0.80)

    counter = current_ask - (gap * rate)
    counter = max(counter, floor)       # never go below floor (on raw value, before rounding)
    counter = min(counter, current_ask)

    # Round AFTER enforcing floor so rounding never sneaks us below it
    counter = _round_price(counter)
    counter = max(counter, _round_price(floor))  # re-enforce after rounding
    return counter


def extract_price_from_message(message: str) -> float | None:
    """
    Context-aware price extraction from a buyer's message.
    Returns the most plausible offered price, or None if no price is found.

    Strategy — two passes, most specific wins:

    Pass 1 — Anchored extraction (high confidence):
      Numbers that appear with an explicit price signal:
        - Preceded by a currency symbol: $150, £99, €200
        - Within 4 tokens of a price-intent keyword:
          offer / pay / accept / take / budget / give / spend /
          how about / willing / looking at / would do / settle / bid

    Pass 2 — Bare number fallback (lower confidence):
      Numbers with no context signal, but filtered by:
        - Minimum $5 (filters size 1-4, quantity 1-4)
        - Not in year range 1900-2099
        - Not immediately followed by unit words that indicate non-price context
          (e.g. "12 inches", "3 years", "size 10", "2 pairs")

    When multiple candidates exist, prefer the one with the strongest context
    signal. Among equal-strength candidates, prefer the first mentioned
    (the buyer's stated offer) rather than the largest.
    """
    # Normalise currency symbols and thousands separators
    cleaned = re.sub(r"[£€¥₹]", "$", message)
    cleaned = re.sub(r"(\d),(\d{3})", r"\1\2", cleaned)   # "$1,500" → "$1500"

    # Number pattern: integer or decimal up to 7 digits
    _NUM = r"\d{1,7}(?:\.\d{1,2})?"

    # ── Pass 1: currency-symbol anchored ─────────────────────────────────────
    # "$150" or "$ 150"
    dollar_matches = re.findall(rf"\$\s*({_NUM})", cleaned)
    anchored: list[float] = [float(v) for v in dollar_matches if _is_plausible_price(float(v))]

    # ── Pass 1b: intent-keyword anchored ─────────────────────────────────────
    # Collect all (position, value) pairs for bare numbers
    all_bare: list[tuple[int, float]] = []
    for m in re.finditer(rf"\b({_NUM})\b", cleaned):
        val = float(m.group(1))
        if _is_plausible_price(val):
            all_bare.append((m.start(), val))

    _INTENT_KEYWORDS = re.compile(
        r"\b(offer|pay|take|accept|give|spend|budget|bid|settle|"
        r"willing|how\s+about|what\s+about|looking\s+at|would\s+do|"
        r"could\s+do|deal\s+at|go\s+for|try|propose)\b",
        re.IGNORECASE,
    )

    keyword_anchored: list[float] = []
    for kw_match in _INTENT_KEYWORDS.finditer(cleaned):
        kw_pos = kw_match.start()
        # Look for a number within ±60 characters of the keyword
        for num_pos, val in all_bare:
            if abs(num_pos - kw_pos) <= 60:
                keyword_anchored.append(val)

    # Merge Pass 1 candidates — prefer first-mentioned among equals
    high_confidence = anchored + keyword_anchored
    if high_confidence:
        # Deduplicate while preserving first-occurrence order
        seen: set[float] = set()
        unique = [v for v in high_confidence if not (v in seen or seen.add(v))]  # type: ignore[func-returns-value]
        return unique[0]  # first mentioned = buyer's actual offer

    # ── Pass 2: bare number fallback ─────────────────────────────────────────
    fallback = [val for _, val in all_bare if not _is_non_price_context(cleaned, val)]
    if fallback:
        return fallback[0]  # first mentioned, not largest

    return None


# ── Price extraction helpers ──────────────────────────────────────────────────

# Hard bounds: nothing below $5 or above $10,000,000 is a negotiation price
_PRICE_MIN = 5.0
_PRICE_MAX = 10_000_000.0

# Year range — 1900–2099 are almost never prices
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")

# Unit words that mark a number as a quantity / measurement, not a price
_NON_PRICE_UNITS = re.compile(
    r"\b(inch(?:es)?|cm|mm|kg|lb|lbs|oz|size|pair|pairs|"
    r"year(?:s)?|month(?:s)?|day(?:s)?|hour(?:s)?|"
    r"piece(?:s)?|item(?:s)?|unit(?:s)?|pack(?:s)?)\b",
    re.IGNORECASE,
)


def _is_plausible_price(value: float) -> bool:
    """True if the number could plausibly be a monetary price."""
    return _PRICE_MIN <= value <= _PRICE_MAX


def _is_non_price_context(text: str, value: float) -> bool:
    """
    True if this bare number looks like a year, size, or quantity rather than a price.
    Checks the surrounding 30 characters for disqualifying signals.
    """
    # Years: 1900-2099
    if _YEAR_RE.search(str(int(value))):
        return True
    # Small integers that are almost certainly sizes or counts
    if value == int(value) and 1 <= value <= 20:
        # Only exclude if there's no $ nearby
        pattern = rf"\$\s*{int(value)}\b|\b{int(value)}\s*\$"
        if not re.search(pattern, text):
            # Check if a unit word appears within 30 chars after the number
            idx = text.find(str(int(value)))
            if idx >= 0:
                window = text[idx:idx + 30]
                if _NON_PRICE_UNITS.search(window):
                    return True
    return False


# ── Helpers ───────────────────────────────────────────────────────────────────

def _discount_pct(price: float, list_price: float) -> float:
    if list_price <= 0:
        return 0.0
    return round(((list_price - price) / list_price) * 100, 2)


def _round_price(price: float) -> float:
    """Round to nearest $0.05 for human-friendly prices."""
    return math.floor(price / 0.05 + 0.5) * 0.05