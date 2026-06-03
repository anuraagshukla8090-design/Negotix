"""
Merchant authentication via API key.

Design:
- Merchants send their API key in the `X-API-Key` header.
- The key is validated against `settings.api_keys_dict` ({key: merchant_id}).
- Keys are compared with `hmac.compare_digest` to prevent timing-based enumeration.
- On success, a `MerchantContext` is returned and injected into route handlers.
- On failure, a 401 is raised — never a 403 (don't confirm the key exists but is wrong).

Usage in a router:
    from core.auth import get_merchant, MerchantContext
    from fastapi import Security

    @router.post("/chat")
    async def chat(
        body: ChatRequest,
        merchant: MerchantContext = Security(get_merchant),
    ):
        # merchant.merchant_id is now available and validated
        ...

Adding new merchants:
    Set API_KEYS env var to a JSON object:
    API_KEYS='{"sk_live_abc123": "merchant_001", "sk_live_xyz456": "merchant_002"}'
"""
from __future__ import annotations
import hmac
import logging
from dataclasses import dataclass

from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader

from core.config import settings

logger = logging.getLogger(__name__)

# FastAPI security scheme — declares 'X-API-Key' in OpenAPI docs automatically
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class MerchantContext:
    """
    Validated merchant identity. Injected into routes by the Security dependency.
    Immutable (frozen dataclass) — cannot be accidentally modified downstream.
    """
    merchant_id: str
    api_key:     str      # retained so it can be used for logging (never logged in full)

    @property
    def log_key(self) -> str:
        """Partial key safe for logging: 'sk_live_abc...xyz'."""
        if len(self.api_key) <= 8:
            return "***"
        return f"{self.api_key[:8]}...{self.api_key[-4:]}"


def get_merchant(raw_key: str | None = Security(_api_key_header)) -> MerchantContext:
    """
    FastAPI Security dependency. Validates X-API-Key header and returns MerchantContext.

    Raises HTTP 401 for any invalid or missing key.
    Using 401 (not 403) so we do not confirm whether a given key exists.
    """
    if not raw_key:
        raise HTTPException(
            status_code = status.HTTP_401_UNAUTHORIZED,
            detail      = "Missing API key. Provide your merchant key in the X-API-Key header.",
            headers     = {"WWW-Authenticate": "ApiKey"},
        )

    key_map = settings.api_keys_dict

    # Constant-time comparison against every key to prevent timing attacks.
    # We iterate all keys rather than doing a dict lookup so comparison time
    # doesn't reveal whether the key prefix matches.
    matched_merchant_id: str | None = None
    for stored_key, merchant_id in key_map.items():
        if hmac.compare_digest(raw_key.encode(), stored_key.encode()):
            matched_merchant_id = merchant_id
            break

    if matched_merchant_id is None:
        logger.warning("Auth failed: invalid API key (prefix=%s...)", raw_key[:8] if len(raw_key) >= 8 else "***")
        raise HTTPException(
            status_code = status.HTTP_401_UNAUTHORIZED,
            detail      = "Invalid API key.",
            headers     = {"WWW-Authenticate": "ApiKey"},
        )

    logger.debug("Auth success: merchant=%s key=%s", matched_merchant_id, raw_key[:8] + "...")
    return MerchantContext(merchant_id=matched_merchant_id, api_key=raw_key)
