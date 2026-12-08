"""
API integration tests.

Runs the real FastAPI app end to end — real router, engine, validator, mock
adapter and session store — with the in-memory store and template replies
configured in conftest.py. No Redis, no LLM, no mocks to keep in sync.
"""
from __future__ import annotations
import asyncio

import pytest
from fastapi.testclient import TestClient

from main import app
from core.session_store import get_store
from schemas.internal import (
    NegotiationSession, NegotiationState, UserContext, Product, PricingRules,
)

API_KEY = {"X-API-Key": "sk_test_key"}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def chat(client, message, session_id=None, user_id="GUEST", product_id="JACK-001"):
    return client.post("/api/v1/chat", headers=API_KEY, json={
        "session_id": session_id,
        "user_id":    user_id,
        "product_id": product_id,
        "platform":   "mock",
        "message":    message,
    })


def confirm(client, session_id, user_id="GUEST"):
    return client.post("/api/v1/confirm-deal", headers=API_KEY,
                       json={"session_id": session_id, "user_id": user_id})


def seed_session(state: NegotiationState, deal_price: float | None = None) -> str:
    """Put a session straight into the store (for edge-case confirm tests)."""
    session = NegotiationSession(
        session_id    = "seeded-session",
        merchant_id   = "test_merchant",
        state         = state,
        deal_price    = deal_price,
        current_price = 200.0,
        user          = UserContext(user_id="USR-001", platform="mock", name="Test User"),
        product       = Product(
            product_id = "JACK-001", name = "Test Jacket",
            pricing    = PricingRules(list_price=200, cost_price=80, min_price=130,
                                      max_discount_pct=20, max_rounds=4),
        ),
    )
    asyncio.run(get_store().create_session(session))
    return session.session_id


# ── System ────────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_reports_zero_setup_mode(self, client):
        data = client.get("/health").json()
        assert data["status"] == "ok"
        assert "mock" in data["platforms"]
        assert data["store"] == "memory"
        assert data["llm"]["mode"] == "template"


class TestAuth:
    def test_chat_requires_api_key(self, client):
        r = client.post("/api/v1/chat", json={
            "user_id": "GUEST", "product_id": "JACK-001", "message": "hi",
        })
        assert r.status_code == 401

    def test_chat_rejects_wrong_api_key(self, client):
        r = client.post("/api/v1/chat", headers={"X-API-Key": "nope"}, json={
            "user_id": "GUEST", "product_id": "JACK-001", "message": "hi",
        })
        assert r.status_code == 401


# ── POST /chat ────────────────────────────────────────────────────────────────

class TestChat:
    def test_new_session_greets_at_list_price(self, client):
        r = chat(client, "Hello, I'm interested in this jacket")
        assert r.status_code == 200
        data = r.json()
        assert data["session_id"]
        assert data["state"] == "offer"
        assert data["price_info"]["list_price"] == 299.0
        assert data["price_info"]["current_offer"] == 299.0

    def test_dev_mode_exposes_engine_trace(self, client):
        data = chat(client, "Would you take $200?").json()
        trace = data["metadata"]["engine_trace"]
        assert trace["offered_price"] == 200.0
        assert trace["verdict"] == "counter"
        assert trace["reply_source"] == "template"
        assert trace["floor"] == pytest.approx(239.2)

    def test_invalid_platform(self, client):
        r = client.post("/api/v1/chat", headers=API_KEY, json={
            "user_id": "GUEST", "product_id": "JACK-001",
            "platform": "nonexistent", "message": "Hello",
        })
        assert r.status_code == 400

    def test_unknown_product(self, client):
        assert chat(client, "hi", product_id="NOPE-999").status_code == 404

    def test_missing_message(self, client):
        r = client.post("/api/v1/chat", headers=API_KEY,
                        json={"user_id": "GUEST", "product_id": "JACK-001"})
        assert r.status_code == 422


# ── Full negotiation flow ─────────────────────────────────────────────────────

class TestNegotiationFlow:
    def test_counter_then_accept_then_confirm(self, client):
        first = chat(client, "Hi! Would you take $200?").json()
        sid   = first["session_id"]
        assert first["state"] == "counter"
        counter = first["price_info"]["current_offer"]
        assert 239.2 <= counter < 299.0

        # Buyer meets the floor → deal
        second = chat(client, "OK, I can do $245", session_id=sid).json()
        assert second["state"] == "accepted"
        assert second["is_terminal"] is True
        assert second["price_info"]["current_offer"] == 245.0

        r = confirm(client, sid)
        assert r.status_code == 200
        assert r.json()["deal_price"] == 245.0
        assert r.json()["confirmation_code"].startswith("MOCK-")

    def test_confirm_is_idempotent(self, client):
        sid = chat(client, "I'll pay $299").json()["session_id"]
        first  = confirm(client, sid).json()
        second = confirm(client, sid).json()
        # A double-click must not create a second order
        assert first["confirmation_code"] == second["confirmation_code"]

    def test_vip_loyalty_price_can_be_confirmed(self, client):
        """
        Regression: VIP deals below the base floor were accepted by the engine
        but rejected (422) at /confirm-deal, which used the non-loyalty floor.
        JACK-001 base floor = $239.20; VIP (USR-004) floor ≈ $206.31.
        """
        data = chat(client, "Would you take $215?", user_id="USR-004").json()
        assert data["state"] == "accepted"
        r = confirm(client, data["session_id"], user_id="USR-004")
        assert r.status_code == 200
        assert r.json()["deal_price"] == 215.0

    def test_terminal_session_rejects_more_messages(self, client):
        sid = chat(client, "I'll pay $299").json()["session_id"]
        assert chat(client, "Actually, lower?", session_id=sid).status_code == 409

    def test_new_chat_after_deal_starts_fresh_session(self, client):
        sid1 = chat(client, "I'll pay $299").json()["session_id"]
        sid2 = chat(client, "Hi again").json()["session_id"]
        assert sid1 != sid2


# ── POST /confirm-deal edge cases ─────────────────────────────────────────────

class TestConfirmDeal:
    def test_confirm_non_accepted_session(self, client):
        sid = seed_session(NegotiationState.COUNTER)
        assert confirm(client, sid, user_id="USR-001").status_code == 409

    def test_confirm_wrong_user(self, client):
        sid = seed_session(NegotiationState.ACCEPTED, deal_price=170.0)
        assert confirm(client, sid, user_id="WRONG-USER").status_code == 403

    def test_confirm_session_not_found(self, client):
        assert confirm(client, "nonexistent").status_code == 404
