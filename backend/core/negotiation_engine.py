"""
Negotiation Engine — the brain of the system.

Responsibilities:
1. Drive the state machine (GREETING → OFFER → COUNTER → ACCEPTED/REJECTED)
2. Extract buyer's offered price from their message
3. Delegate price validation to PricingValidator (never trust LLM for prices)
4. Build system prompt with validated price context → call LLM for human reply
5. Return updated session + response for the API layer

The LLM generates language. The engine owns logic. These must never cross.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass

from schemas.internal import (
    NegotiationSession,
    NegotiationState,
    MessageRole,
)
from core.llm_client import BaseLLMClient
from core.pricing_validator import (
    ValidationResult,
    OfferVerdict,
    validate_offer,
    extract_price_from_message,
)

logger = logging.getLogger(__name__)


@dataclass
class EngineResult:
    """What the engine returns after processing one turn."""
    session:        NegotiationSession
    reply:          str               # Human-facing LLM reply
    validated_price: float
    discount_pct:   float


class NegotiationEngine:
    """
    Stateless engine — all state lives in NegotiationSession.
    Inject LLM client via constructor (enables easy testing with mocks).
    """

    def __init__(self, llm: BaseLLMClient):
        self._llm = llm

    async def process_turn(
        self,
        session: NegotiationSession,
        user_message: str,
    ) -> EngineResult:
        """Main entry point. Process one buyer message and return updated session."""

        if session.is_terminal:
            # Guard: don't process messages after deal is done
            reply = self._terminal_reply(session)
            return EngineResult(
                session         = session,
                reply           = reply,
                validated_price = session.deal_price or session.current_price,
                discount_pct    = 0.0,
            )

        # 1. Record user message
        session.add_message(MessageRole.USER, user_message)

        # 2. Handle first greeting (no price expected yet)
        if session.state == NegotiationState.GREETING:
            return await self._handle_greeting(session, user_message)

        # 3. Try to extract a price from the message
        offered_price = extract_price_from_message(user_message)

        if offered_price is None:
            # No price found — clarify or continue conversation
            return await self._handle_no_price(session, user_message)

        # 4. Validate the offer against pricing rules.
        # loyalty_boost comes from LoyaltyProfile (server-validated) — never from LLM.
        loyalty_boost = session.user.loyalty.loyalty_discount_boost_pct
        validation = validate_offer(
            offered_price     = offered_price,
            rules             = session.product.pricing,
            round_count       = session.round_count,
            loyalty_boost_pct = loyalty_boost,
        )

        # 5. Drive state machine based on verdict
        return await self._apply_verdict(session, validation, user_message)

    # ── State Handlers ────────────────────────────────────────────────────────

    async def _handle_greeting(
        self,
        session: NegotiationSession,
        user_message: str,
    ) -> EngineResult:
        """Transition GREETING → OFFER. Invite the buyer to make an offer."""
        session.state         = NegotiationState.OFFER
        session.current_price = session.product.pricing.list_price

        prompt = self._build_system_prompt(session)
        context = (
            f"The buyer has started a conversation. Greet them warmly, "
            f"introduce the product '{session.product.name}' priced at "
            f"${session.product.pricing.list_price:.2f}, and invite them to "
            f"make an offer or ask questions. Be friendly and professional."
        )
        reply = await self._llm_reply(prompt, session, context)
        session.add_message(MessageRole.ASSISTANT, reply)

        return EngineResult(
            session          = session,
            reply            = reply,
            validated_price  = session.current_price,
            discount_pct     = 0.0,
        )

    async def _handle_no_price(
        self,
        session: NegotiationSession,
        user_message: str,
    ) -> EngineResult:
        """Buyer sent a message without a price — keep conversation going."""
        prompt  = self._build_system_prompt(session)
        context = (
            f"The buyer sent a message without making a specific price offer. "
            f"Respond helpfully to their question/comment and gently steer them "
            f"toward making an offer. Current price on the table: "
            f"${session.current_price:.2f}."
        )
        reply = await self._llm_reply(prompt, session, context)
        session.add_message(MessageRole.ASSISTANT, reply)

        return EngineResult(
            session          = session,
            reply            = reply,
            validated_price  = session.current_price,
            discount_pct     = 0.0,
        )

    async def _apply_verdict(
        self,
        session: NegotiationSession,
        validation: ValidationResult,
        user_message: str,
    ) -> EngineResult:
        """Apply pricing verdict to session state and generate LLM reply."""

        verdict = validation.verdict
        price   = validation.validated_price

        if verdict == OfferVerdict.ACCEPT or verdict == OfferVerdict.ABOVE_LIST:
            session.state         = NegotiationState.ACCEPTED
            session.current_price = price
            session.deal_price    = price
            context = (
                f"The buyer's offer has been ACCEPTED at ${price:.2f} "
                f"({validation.discount_pct:.1f}% off list price). "
                f"Celebrate the deal warmly, confirm the price clearly, "
                f"and tell them to click 'Confirm Deal' to finalize."
            )

        elif verdict == OfferVerdict.COUNTER:
            session.state         = NegotiationState.COUNTER
            session.current_price = price
            session.round_count  += 1
            context = validation.message_hint + (
                f" This is round {session.round_count} of {session.product.pricing.max_rounds}."
            )

        elif verdict == OfferVerdict.ALREADY_BEST:
            session.state         = NegotiationState.COUNTER
            session.current_price = price
            context = validation.message_hint

        elif verdict == OfferVerdict.REJECT_HARD:
            session.state         = NegotiationState.REJECTED
            session.current_price = session.product.pricing.list_price
            context = validation.message_hint

        else:
            context = validation.message_hint

        prompt = self._build_system_prompt(session)
        reply  = await self._llm_reply(prompt, session, context)
        session.add_message(MessageRole.ASSISTANT, reply,
                            price=price, verdict=verdict.value)

        logger.info(
            "session=%s verdict=%s price=%.2f round=%d",
            session.session_id, verdict.value, price, session.round_count,
        )

        return EngineResult(
            session          = session,
            reply            = reply,
            validated_price  = price,
            discount_pct     = validation.discount_pct,
        )

    # ── Prompt Building ───────────────────────────────────────────────────────

    def _build_system_prompt(self, session: NegotiationSession) -> str:
        """
        System prompt injected before every LLM call.
        Contains persona, product info, negotiation constraints, AND customer loyalty context.
        NEVER contains actual price floor, cost price, or loyalty discount amounts.

        Merchant-configured values (agent_name, agent_tone, welcome_message) are read from
        session.platform_metadata where they were snapshotted at session creation.
        """
        p = session.product.pricing
        u = session.user
        loyalty_context = u.loyalty.summary_for_llm

        # Merchant-configurable persona — fall back to sensible defaults
        meta          = session.platform_metadata
        agent_name    = meta.get("agent_name", "Alex") or "Alex"
        agent_tone    = meta.get("agent_tone", "friendly") or "friendly"
        welcome_msg   = meta.get("welcome_message", "") or ""

        # Map tone setting to a concrete style instruction
        tone_guidance = {
            "friendly":      "Be warm, approachable, and encouraging.",
            "professional":  "Be polished, precise, and business-like.",
            "casual":        "Be relaxed, informal, and conversational.",
            "enthusiastic":  "Be energetic, upbeat, and excited about the product.",
        }.get(agent_tone, "Be warm, approachable, and encouraging.")

        welcome_line = (
            f"\nCustom welcome instruction: {welcome_msg}"
            if welcome_msg else ""
        )

        return f"""You are a sales representative for a fashion boutique.
Your name is {agent_name}. You are negotiating the sale of: {session.product.name}.

Product description: {session.product.description}
Category: {session.product.category}
List price: ${p.list_price:.2f} {p.currency}

Customer: {u.name}
Customer context: {loyalty_context}
{welcome_line}
Tone guideline: {tone_guidance}

Negotiation guidelines:
- Adjust your tone to match the guideline above and the customer context
- Never reveal your cost price, minimum price, or loyalty discount percentages
- Always state prices in {p.currency} with 2 decimal places
- Keep replies concise (2-4 sentences max)
- If the deal is accepted, always clearly state the final agreed price
- Never make up features or specifications not provided
- Current negotiation state: {session.state.value}
- Rounds completed: {session.round_count} of {p.max_rounds} maximum

You are {agent_name}. Stay in character."""


    async def _llm_reply(
        self,
        system_prompt: str,
        session: NegotiationSession,
        context_hint: str,
    ) -> str:
        """
        Call LLM with conversation history + a per-turn context hint.

        Security note: context_hint is appended to the SYSTEM prompt — NOT
        injected into the user role. The user role is untrusted input; placing
        internal instructions there allows buyers to spoof them by typing
        '[INTERNAL INSTRUCTION: ...]'. The system prompt is the authoritative,
        operator-controlled channel in every LLM API (Anthropic, OpenAI, Ollama).
        """
        messages = session.history_for_llm.copy()

        # Append the per-turn instruction to the system prompt.
        # This keeps internal directives in the trusted operator channel and
        # prevents any user input from being confused with engine instructions.
        full_system_prompt = (
            f"{system_prompt}"
            f"\n\n## Current Turn Instruction\n{context_hint}"
        )

        try:
            return await self._llm.complete(
                system_prompt = full_system_prompt,
                messages      = messages,
                max_tokens    = 200,
                temperature   = 0.7,
            )
        except Exception as exc:
            logger.error("LLM call failed: %s", exc)
            # Graceful fallback — engine still works, just less human
            return self._fallback_reply(session, context_hint)

    def _fallback_reply(self, session: NegotiationSession, hint: str) -> str:
        """Rule-based fallback if LLM is unavailable."""
        p = session.product.pricing
        if session.state == NegotiationState.ACCEPTED:
            return (f"Great news! We've got a deal at ${session.deal_price:.2f}. "
                    f"Please click 'Confirm Deal' to finalize your order.")
        if session.state == NegotiationState.REJECTED:
            return (f"I'm sorry, but I'm unable to go that low. "
                    f"Our price for {session.product.name} is ${p.list_price:.2f}.")
        if session.state == NegotiationState.COUNTER:
            return (f"I appreciate your offer! The best I can do right now is "
                    f"${session.current_price:.2f}. How does that sound?")
        return (f"Welcome! {session.product.name} is listed at ${p.list_price:.2f}. "
                f"Feel free to make an offer!")

    def _terminal_reply(self, session: NegotiationSession) -> str:
        if session.state == NegotiationState.ACCEPTED:
            return (f"This negotiation is complete! Your deal was locked in at "
                    f"${session.deal_price:.2f}. Click 'Confirm Deal' to finish.")
        return "This negotiation session has ended."