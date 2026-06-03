"""
Shopify HTTP client.

Wraps httpx.AsyncClient with:
- Shopify Admin API auth headers
- API version pinning
- Rate limit handling (Shopify: 2 req/s on REST, leaky-bucket)
- Structured error mapping → domain exceptions

One instance per ShopifyAdapter (per shop domain).
"""
from __future__ import annotations
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Shopify REST bucket refills at ~2 req/s (40 calls, refill 2/s)
# We add a small retry on 429 rather than a hard sleep.
_MAX_RETRIES = 3


class ShopifyAPIError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"Shopify API error {status}: {body}")
        self.status = status


class ShopifyClient:
    """Async HTTP client for the Shopify Admin REST API."""

    def __init__(self, shop_domain: str, access_token: str, api_version: str = "2024-01"):
        """
        Args:
            shop_domain:  e.g. 'my-store.myshopify.com'
            access_token: OAuth access token or private app password
            api_version:  Shopify API version string, e.g. '2024-01'
        """
        self._base = f"https://{shop_domain}/admin/api/{api_version}"
        self._headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self._client = httpx.AsyncClient(
            base_url = self._base,
            headers  = self._headers,
            timeout  = httpx.Timeout(10.0),
        )

    async def get(self, path: str, **params: Any) -> dict:
        """GET {base}/{path} with optional query params."""
        for attempt in range(_MAX_RETRIES):
            resp = await self._client.get(path, params=params or None)
            if resp.status_code == 429:
                # Shopify rate limit — retry after Retry-After header (default 1s)
                import asyncio
                retry_after = float(resp.headers.get("Retry-After", "1.0"))
                logger.warning("Shopify rate limit hit; retrying in %.1fs (attempt %d)", retry_after, attempt + 1)
                await asyncio.sleep(retry_after)
                continue
            self._raise_for_status(resp)
            return resp.json()
        raise ShopifyAPIError(429, "Rate limit exceeded after retries")

    async def post(self, path: str, body: dict) -> dict:
        """POST {base}/{path} with JSON body."""
        resp = await self._client.post(path, json=body)
        self._raise_for_status(resp)
        return resp.json()

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _raise_for_status(resp: httpx.Response) -> None:
        if resp.status_code >= 400:
            raise ShopifyAPIError(resp.status_code, resp.text[:500])
