"""
Central configuration – loaded once at startup from environment variables.
All other modules import `settings` from here; never read os.environ directly.
"""
import json
from functools import lru_cache
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM ───────────────────────────────────────────────────
    # "none" = no LLM: deterministic template replies (great for demos and tests)
    llm_provider: Literal["anthropic", "openai", "openrouter", "ollama", "none"] = "anthropic"
    llm_model: str = "claude-opus-4-5"

    anthropic_api_key: str = ""
    openai_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    ollama_base_url: str = "http://localhost:11434"

    # ── Merchant Auth ─────────────────────────────────────────
    # JSON string: '{"sk_live_abc": "merchant_001", "sk_live_xyz": "merchant_002"}'
    # In production: set via environment variable, never commit to source control.
    # In development: a default demo key is provided so the server starts without config.
    api_keys: str = '{"sk_dev_demo": "demo_merchant"}'

    # ── Redis ─────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    session_ttl_seconds: int = 3600

    # ── Negotiation Engine ────────────────────────────────────
    default_max_discount_pct: float = 20.0
    default_min_margin_pct: float = 10.0

    # ── Platform Adapter ─────────────────────────────────────────
    platform_adapter: str = "mock"

    # ── Shopify ────────────────────────────────────────────────
    shopify_api_key:         str   = ""              # From partners.shopify.com app
    shopify_api_secret:      str   = ""              # Used to verify OAuth HMAC
    shopify_api_version:     str   = "2024-01"       # Shopify API version to pin
    shopify_max_discount_pct: float = 20.0            # Global fallback for all products
    # Public URL where Shopify can reach your callback (no trailing slash)
    # e.g. https://yourdomain.com  or  http://localhost:8000 for dev tunnels
    app_public_url:          str   = "http://localhost:8000"

    # ── App ───────────────────────────────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    # Origins allowed for the embeddable widget iframe.
    # In production, add the Shopify storefront domain, e.g. "https://my-store.myshopify.com"
    # Separate multiple origins with commas.
    widget_origins: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        base    = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        widget  = [o.strip() for o in self.widget_origins.split(",") if o.strip()]
        return list(dict.fromkeys(base + widget))  # deduplicate, preserve order

    @property
    def api_keys_dict(self) -> dict[str, str]:
        """Parsed {api_key: merchant_id} mapping. Fails loudly on bad JSON."""
        try:
            return json.loads(self.api_keys)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"API_KEYS env var is not valid JSON: {exc}. "
                "Expected format: '{\"sk_live_abc\": \"merchant_001\"}'"
            ) from exc

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Singleton – cached after first call."""
    return Settings()


# Module-level convenience alias
settings = get_settings()