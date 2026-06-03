"""
Integration tests for the API endpoints.
Uses TestClient with mocked Redis and LLM — no external services needed.
"""
from __future__ import annotations
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient

from main import app
from schemas.internal import (
    NegotiationSession, NegotiationState, UserContext, Product, PricingRules
)


# ── Shared test fixtures ───────────────────────────────────────────────────────

def make_session(state=NegotiationState.OFFER, deal_price=None) -> NegotiationSession:
    return NegotiationSession(
        session_id    = "test-session-abc",
        state         = state,
        deal_price    = deal_price,
        current_price = 200.0,
        user          = UserContext(user_id="USR-001", platform="mock", name="Test User"),
        product       = Product(
            product_id  = "JACK-001",
            name        = "Test Jacket",
            description = "A test jacket",
            category    = "jackets",
            pricing     = PricingRules(
                list_price=200, cost_price=80, min_price=130,
                max_discount_pct=20, max_rounds=4
            ),
        ),
    )


# ── /health ───────────────────────────────────────────────────────────────────

class TestHealth:
    def test_health_returns_ok(self):
        with patch("core.session_store.SessionStore.connect", new_callable=AsyncMock):
            with patch("core.session_store.SessionStore.disconnect", new_callable=AsyncMock):
                with TestClient(app) as client:
                    response = client.get("/health")
                    assert response.status_code == 200
                    data = response.json()
                    assert data["status"] == "ok"
                    assert "mock" in data["platforms"]


# ── POST /api/v1/chat ─────────────────────────────────────────────────────────

class TestChat:
    @pytest.fixture(autouse=True)
    def mock_deps(self):
        session = make_session(state=NegotiationState.GREETING)

        with patch("core.session_store.SessionStore.connect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.disconnect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.find_active_session",
                   new_callable=AsyncMock, return_value=None), \
             patch("core.session_store.SessionStore.get_session",
                   new_callable=AsyncMock, return_value=session), \
             patch("core.session_store.SessionStore.create_session",
                   new_callable=AsyncMock, return_value="test-session-abc"), \
             patch("core.session_store.SessionStore.save_session",
                   new_callable=AsyncMock), \
             patch("core.llm_client.get_llm_client") as mock_llm_factory:

            mock_llm = AsyncMock()
            mock_llm.complete = AsyncMock(return_value="Welcome! Would you like to make an offer?")
            mock_llm_factory.return_value = mock_llm
            yield

    def test_chat_new_session(self):
        with TestClient(app) as client:
            response = client.post("/api/v1/chat", json={
                "user_id":    "USR-001",
                "product_id": "JACK-001",
                "platform":   "mock",
                "message":    "Hello, I'm interested in this jacket",
            })
            assert response.status_code == 200
            data = response.json()
            assert "session_id" in data
            assert "reply" in data
            assert "state" in data
            assert "price_info" in data
            assert data["price_info"]["list_price"] == 200.0

    def test_chat_invalid_platform(self):
        with TestClient(app) as client:
            response = client.post("/api/v1/chat", json={
                "user_id":    "USR-001",
                "product_id": "JACK-001",
                "platform":   "nonexistent",
                "message":    "Hello",
            })
            assert response.status_code == 400

    def test_chat_missing_message(self):
        with TestClient(app) as client:
            response = client.post("/api/v1/chat", json={
                "user_id":    "USR-001",
                "product_id": "JACK-001",
            })
            assert response.status_code == 422  # Pydantic validation error


# ── POST /api/v1/confirm-deal ─────────────────────────────────────────────────

class TestConfirmDeal:
    def test_confirm_accepted_deal(self):
        session = make_session(state=NegotiationState.ACCEPTED, deal_price=170.0)

        with patch("core.session_store.SessionStore.connect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.disconnect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.get_session",
                   new_callable=AsyncMock, return_value=session):

            with TestClient(app) as client:
                response = client.post("/api/v1/confirm-deal", json={
                    "session_id": "test-session-abc",
                    "user_id":    "USR-001",
                })
                assert response.status_code == 200
                data = response.json()
                assert data["deal_price"] == 170.0
                assert "confirmation_code" in data
                assert data["confirmation_code"].startswith("MOCK-")

    def test_confirm_non_accepted_session(self):
        session = make_session(state=NegotiationState.COUNTER)

        with patch("core.session_store.SessionStore.connect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.disconnect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.get_session",
                   new_callable=AsyncMock, return_value=session):

            with TestClient(app) as client:
                response = client.post("/api/v1/confirm-deal", json={
                    "session_id": "test-session-abc",
                    "user_id":    "USR-001",
                })
                assert response.status_code == 409

    def test_confirm_wrong_user(self):
        session = make_session(state=NegotiationState.ACCEPTED, deal_price=170.0)

        with patch("core.session_store.SessionStore.connect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.disconnect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.get_session",
                   new_callable=AsyncMock, return_value=session):

            with TestClient(app) as client:
                response = client.post("/api/v1/confirm-deal", json={
                    "session_id": "test-session-abc",
                    "user_id":    "WRONG-USER",
                })
                assert response.status_code == 403

    def test_confirm_session_not_found(self):
        with patch("core.session_store.SessionStore.connect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.disconnect", new_callable=AsyncMock), \
             patch("core.session_store.SessionStore.get_session",
                   new_callable=AsyncMock, return_value=None):

            with TestClient(app) as client:
                response = client.post("/api/v1/confirm-deal", json={
                    "session_id": "nonexistent",
                    "user_id":    "USR-001",
                })
                assert response.status_code == 404