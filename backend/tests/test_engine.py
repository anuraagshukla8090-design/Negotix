"""
Unit tests for the negotiation engine and pricing validator.
No Redis, no LLM, no network — fully isolated.
"""
from __future__ import annotations
import pytest
from unittest.mock import AsyncMock, MagicMock

from schemas.internal import (
    NegotiationSession, NegotiationState, UserContext, Product, PricingRules, MessageRole
)
from core.pricing_validator import (
    validate_offer, compute_counter_offer, extract_price_from_message,
    OfferVerdict
)
from core.negotiation_engine import NegotiationEngine


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def pricing_rules():
    return PricingRules(
        list_price       = 200.00,
        cost_price       = 80.00,
        min_price        = 120.00,
        max_discount_pct = 20.0,
        max_rounds       = 4,
        currency         = "USD",
    )

@pytest.fixture
def product(pricing_rules):
    return Product(
        product_id  = "TEST-001",
        name        = "Test Jacket",
        description = "A test product",
        category    = "jackets",
        pricing     = pricing_rules,
    )

@pytest.fixture
def user():
    return UserContext(user_id="USR-TEST", platform="mock", name="Test User")

@pytest.fixture
def session(user, product):
    return NegotiationSession(
        session_id    = "test-session-123",
        user          = user,
        product       = product,
        current_price = product.pricing.list_price,
    )

@pytest.fixture
def mock_llm():
    llm = AsyncMock()
    llm.complete = AsyncMock(return_value="Great offer! Let me think about that.")
    return llm

@pytest.fixture
def engine(mock_llm):
    return NegotiationEngine(llm=mock_llm)


# ── PricingRules tests ────────────────────────────────────────────────────────

class TestPricingRules:
    def test_absolute_min_price_respects_discount_floor(self, pricing_rules):
        # max_discount_pct=20 → floor = 200 * 0.8 = 160
        # min_price=120 < 160 → absolute_min should be 160
        assert pricing_rules.absolute_min_price == pytest.approx(160.0)

    def test_absolute_min_price_respects_min_price(self):
        rules = PricingRules(
            list_price=200, cost_price=80, min_price=170,
            max_discount_pct=20, max_rounds=4
        )
        # min_price=170 > discount_floor=160 → absolute_min should be 170
        assert rules.absolute_min_price == pytest.approx(170.0)

    def test_invalid_cost_above_list(self):
        with pytest.raises(ValueError, match="cost_price must be less than list_price"):
            PricingRules(list_price=100, cost_price=150, min_price=120, max_discount_pct=20, max_rounds=4)

    def test_invalid_min_below_cost(self):
        with pytest.raises(ValueError, match="min_price cannot be below cost_price"):
            PricingRules(list_price=200, cost_price=100, min_price=90, max_discount_pct=20, max_rounds=4)


# ── validate_offer tests ──────────────────────────────────────────────────────

class TestValidateOffer:
    def test_offer_above_list_price(self, pricing_rules):
        result = validate_offer(250.0, pricing_rules, round_count=0)
        assert result.verdict == OfferVerdict.ABOVE_LIST
        assert result.validated_price == pricing_rules.list_price

    def test_offer_at_floor_accepted(self, pricing_rules):
        floor = pricing_rules.absolute_min_price  # 160.0
        result = validate_offer(floor, pricing_rules, round_count=0)
        assert result.verdict == OfferVerdict.ACCEPT

    def test_offer_above_floor_accepted(self, pricing_rules):
        result = validate_offer(175.0, pricing_rules, round_count=1)
        assert result.verdict == OfferVerdict.ACCEPT
        assert result.validated_price == pytest.approx(175.0)

    def test_offer_below_floor_triggers_counter(self, pricing_rules):
        result = validate_offer(140.0, pricing_rules, round_count=0)
        assert result.verdict == OfferVerdict.COUNTER
        assert result.validated_price >= pricing_rules.absolute_min_price

    def test_insultingly_low_offer_rejected(self, pricing_rules):
        result = validate_offer(10.0, pricing_rules, round_count=0)
        assert result.verdict == OfferVerdict.REJECT_HARD

    def test_max_rounds_returns_best_price(self, pricing_rules):
        result = validate_offer(100.0, pricing_rules, round_count=4)
        assert result.verdict == OfferVerdict.ALREADY_BEST
        assert result.validated_price == pricing_rules.absolute_min_price

    def test_counter_never_below_floor(self, pricing_rules):
        # Offer just above insult threshold
        result = validate_offer(110.0, pricing_rules, round_count=0)
        if result.verdict == OfferVerdict.COUNTER:
            assert result.validated_price >= pricing_rules.absolute_min_price


# ── compute_counter_offer tests ───────────────────────────────────────────────

class TestComputeCounterOffer:
    def test_counter_decreases_each_round(self, pricing_rules):
        counter_r0 = compute_counter_offer(100.0, pricing_rules, round_count=0)
        counter_r1 = compute_counter_offer(100.0, pricing_rules, round_count=1)
        counter_r2 = compute_counter_offer(100.0, pricing_rules, round_count=2)
        # Later rounds → more concession → lower counter
        assert counter_r0 >= counter_r1 >= counter_r2

    def test_counter_never_below_floor(self, pricing_rules):
        floor = pricing_rules.absolute_min_price
        for round_count in range(5):
            counter = compute_counter_offer(50.0, pricing_rules, round_count=round_count)
            assert counter >= floor, f"Round {round_count}: counter {counter} < floor {floor}"

    def test_counter_never_above_list(self, pricing_rules):
        counter = compute_counter_offer(150.0, pricing_rules, round_count=0)
        assert counter <= pricing_rules.list_price


# ── extract_price_from_message tests ─────────────────────────────────────────

class TestExtractPrice:
    @pytest.mark.parametrize("message,expected", [
        ("How about $150?",            150.0),
        ("I'll pay 175 dollars",       175.0),
        ("Would you take 200.00?",     200.0),
        ("My offer is $99.99",         99.99),
        ("Can we do £180?",            180.0),
        ("I want this for free",       None),
        ("Hello there!",               None),
        ("How about 150 or maybe 160", 160.0),   # Takes largest
    ])
    def test_price_extraction(self, message, expected):
        result = extract_price_from_message(message)
        if expected is None:
            assert result is None
        else:
            assert result == pytest.approx(expected)


# ── NegotiationEngine tests ───────────────────────────────────────────────────

class TestNegotiationEngine:
    @pytest.mark.asyncio
    async def test_greeting_transitions_to_offer(self, engine, session):
        assert session.state == NegotiationState.GREETING
        result = await engine.process_turn(session, "Hi, I'm interested in this jacket")
        assert result.session.state == NegotiationState.OFFER

    @pytest.mark.asyncio
    async def test_accepted_offer_sets_deal_price(self, engine, session):
        session.state = NegotiationState.OFFER
        # Offer at list price → should be accepted
        result = await engine.process_turn(session, "I'll pay the full $200")
        assert result.session.state == NegotiationState.ACCEPTED
        assert result.session.deal_price is not None

    @pytest.mark.asyncio
    async def test_low_offer_triggers_counter(self, engine, session):
        session.state = NegotiationState.OFFER
        result = await engine.process_turn(session, "How about $140?")
        assert result.session.state == NegotiationState.COUNTER
        assert result.session.round_count == 1

    @pytest.mark.asyncio
    async def test_terminal_session_not_processed(self, engine, session):
        session.state      = NegotiationState.ACCEPTED
        session.deal_price = 180.0
        result = await engine.process_turn(session, "Can I get a better deal?")
        # State must not change
        assert result.session.state == NegotiationState.ACCEPTED
        assert result.session.deal_price == 180.0

    @pytest.mark.asyncio
    async def test_llm_failure_uses_fallback(self, session):
        """Engine should work even if LLM raises an exception."""
        failing_llm = AsyncMock()
        failing_llm.complete = AsyncMock(side_effect=RuntimeError("LLM down"))
        engine = NegotiationEngine(llm=failing_llm)

        session.state = NegotiationState.OFFER
        result = await engine.process_turn(session, "How about $200?")
        # Should not raise; fallback reply is used
        assert result.reply != ""
        assert result.session is not None

    @pytest.mark.asyncio
    async def test_round_limit_enforced(self, engine, session):
        """After max_rounds, engine must not let buyer go lower."""
        session.state       = NegotiationState.COUNTER
        session.round_count = session.product.pricing.max_rounds  # exhausted
        result = await engine.process_turn(session, "How about $50?")
        # Should get ALREADY_BEST or REJECT_HARD, never go below floor
        floor = session.product.pricing.absolute_min_price
        assert result.validated_price >= floor