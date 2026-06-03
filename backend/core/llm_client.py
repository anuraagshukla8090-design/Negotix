"""
Config-driven LLM client.

Supports: Anthropic Claude | OpenAI GPT | Ollama (local)
Swap providers by changing LLM_PROVIDER in .env — zero code changes.

Trust boundary:
- This module ONLY generates text.
- It never makes pricing decisions.
- Price context is injected INTO the prompt AFTER validation.
"""
from __future__ import annotations
import logging
from abc import ABC, abstractmethod
from typing import Optional

from .config import settings

logger = logging.getLogger(__name__)


# ── Abstract Base ─────────────────────────────────────────────────────────────

class BaseLLMClient(ABC):
    """All LLM providers implement this interface."""

    @abstractmethod
    async def complete(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int = 300,
        temperature: float = 0.7,
    ) -> str:
        """Return the assistant's reply text only."""
        ...


# ── Anthropic ─────────────────────────────────────────────────────────────────

class AnthropicClient(BaseLLMClient):
    def __init__(self, api_key: str, model: str):
        import anthropic
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model  = model

    async def complete(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int = 300,
        temperature: float = 0.7,
    ) -> str:
        response = await self._client.messages.create(
            model       = self._model,
            system      = system_prompt,
            messages    = messages,
            max_tokens  = max_tokens,
            temperature = temperature,
        )
        return response.content[0].text.strip()


# ── OpenAI ────────────────────────────────────────────────────────────────────

class OpenAIClient(BaseLLMClient):
    def __init__(self, api_key: str, model: str, base_url: str | None = None):
        from openai import AsyncOpenAI
        self._client = AsyncOpenAI(
            api_key  = api_key,
            base_url = base_url,
        )
        self._model = model

    async def complete(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int = 300,
        temperature: float = 0.7,
    ) -> str:
        full_messages = [{"role": "system", "content": system_prompt}] + messages
        response = await self._client.chat.completions.create(
            model       = self._model,
            messages    = full_messages,
            max_tokens  = max_tokens,
            temperature = temperature,
        )
        return response.choices[0].message.content.strip()


# ── Ollama (local) ────────────────────────────────────────────────────────────

class OllamaClient(BaseLLMClient):
    def __init__(self, base_url: str, model: str):
        import httpx
        self._client   = httpx.AsyncClient(base_url=base_url, timeout=60.0)
        self._model    = model

    async def complete(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int = 300,
        temperature: float = 0.7,
    ) -> str:
        full_messages = [{"role": "system", "content": system_prompt}] + messages
        payload = {
            "model":   self._model,
            "messages": full_messages,
            "stream":  False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        response = await self._client.post("/api/chat", json=payload)
        response.raise_for_status()
        return response.json()["message"]["content"].strip()


# ── Factory ───────────────────────────────────────────────────────────────────

_client: Optional[BaseLLMClient] = None

def get_llm_client() -> BaseLLMClient:
    """Singleton. Returns the configured LLM client."""
    global _client
    if _client is not None:
        return _client

    provider = settings.llm_provider
    model    = settings.llm_model

    if provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        _client = AnthropicClient(settings.anthropic_api_key, model)

    elif provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        _client = OpenAIClient(settings.openai_api_key, model)

    elif provider == "openrouter":
        # OpenRouter is OpenAI-compatible — reuses OpenAIClient with a different base URL.
        # Uses OPENROUTER_API_KEY; falls back to OPENAI_API_KEY for convenience.
        key = settings.openrouter_api_key or settings.openai_api_key
        if not key:
            raise RuntimeError("OPENROUTER_API_KEY (or OPENAI_API_KEY) is not set")
        _client = OpenAIClient(key, model, base_url=settings.openrouter_base_url)

    elif provider == "ollama":
        _client = OllamaClient(settings.ollama_base_url, model)

    else:
        raise RuntimeError(f"Unknown LLM_PROVIDER: {provider!r}")

    logger.info("LLM client initialized: provider=%s model=%s", provider, model)
    return _client