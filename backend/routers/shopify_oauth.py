"""
Shopify OAuth installation flow.

Two endpoints:

GET /shopify/install?shop=my-store.myshopify.com
  → Redirects the merchant to Shopify's permission grant page.

GET /shopify/callback?code=...&shop=...&hmac=...&state=...
  → Shopify redirects here after merchant approves.
  → Validates HMAC + CSRF, exchanges code for access token,
     stores token in Redis, registers ShopifyAdapter.

To use:
  1. Set SHOPIFY_API_KEY and SHOPIFY_API_SECRET in .env
  2. Set APP_PUBLIC_URL to your public URL (ngrok for dev, real domain in prod)
  3. In Shopify Partner dashboard, set the "App URL" and "Allowed redirection URL" to:
       {APP_PUBLIC_URL}/shopify/callback

Security:
  - HMAC verification prevents spoofed callbacks (Shopify signs every request)
  - CSRF state token prevents cross-site request forgery
  - Tokens stored in Redis with no TTL (permanent, deleted only on uninstall webhook)
"""
from __future__ import annotations
import hashlib
import hmac
import json
import logging
import secrets
import urllib.parse

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from core.config import settings
from core.session_store import get_store
from adapters.registry import get_registry
from adapters.shopify.adapter import ShopifyAdapter

logger = logging.getLogger(__name__)
router = APIRouter(tags=["shopify-oauth"])

# Required Shopify API permission scopes
_SCOPES = "read_products,read_customers,write_price_rules,write_discount_codes"

# Redis key patterns
_STATE_KEY_PREFIX = "shopify:oauth:state:"    # → expires in 10 min (CSRF protection)
_TOKEN_KEY_PREFIX = "shopify:token:"           # → permanent (until uninstall)
_STATE_TTL = 600  # 10 minutes


# ── Install endpoint ──────────────────────────────────────────────────────────

@router.get("/shopify/install")
async def shopify_install(shop: str):
    """
    Entry point for Shopify app installation.
    Merchant navigates to: GET /shopify/install?shop=my-store.myshopify.com

    Validates the shop domain format, generates a CSRF state token,
    then redirects to Shopify's OAuth authorization page.
    """
    shop = _clean_shop_domain(shop)
    if not _is_valid_shop_domain(shop):
        raise HTTPException(status_code=400, detail=f"Invalid shop domain: {shop!r}")

    if not settings.shopify_api_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "Shopify OAuth is not configured. "
                "Set SHOPIFY_API_KEY and SHOPIFY_API_SECRET in .env and "
                "ensure APP_PUBLIC_URL points to your public URL."
            ),
        )

    # Generate CSRF state token and store it temporarily in Redis
    state = secrets.token_urlsafe(32)
    store = get_store()
    if store._client:
        await store._client.setex(f"{_STATE_KEY_PREFIX}{state}", _STATE_TTL, shop)

    redirect_uri = f"{settings.app_public_url}/shopify/callback"

    auth_url = (
        f"https://{shop}/admin/oauth/authorize"
        f"?client_id={settings.shopify_api_key}"
        f"&scope={_SCOPES}"
        f"&redirect_uri={urllib.parse.quote(redirect_uri, safe='')}"
        f"&state={state}"
    )

    logger.info("Shopify install: redirecting shop=%s to OAuth", shop)
    return RedirectResponse(url=auth_url)


# ── Callback endpoint ─────────────────────────────────────────────────────────

@router.get("/shopify/callback")
async def shopify_callback(
    shop:      str,
    code:      str,
    hmac_val:  str = None,
    state:     str = None,
    request:   Request = None,
):
    """
    Shopify redirects here after the merchant approves the app.
    Validates the HMAC signature and CSRF state, then:
      1. Exchanges code for a permanent access token
      2. Stores the token in Redis
      3. Registers a ShopifyAdapter for this shop
      4. Redirects the merchant to their control panel
    """
    # Re-read hmac from query params (FastAPI alias needed because 'hmac' is a stdlib module)
    query_params = dict(request.query_params) if request else {}
    hmac_val = query_params.get("hmac", hmac_val or "")

    shop = _clean_shop_domain(shop)

    # 1. Validate HMAC (Shopify signs the callback URL)
    if not _verify_shopify_hmac(query_params, hmac_val):
        logger.warning("Shopify callback: HMAC validation failed for shop=%s", shop)
        raise HTTPException(status_code=403, detail="HMAC validation failed")

    # 2. Validate CSRF state token
    store = get_store()
    if store._client and state:
        expected_shop = await store._client.get(f"{_STATE_KEY_PREFIX}{state}")
        if not expected_shop or expected_shop != shop:
            logger.warning("Shopify callback: invalid state for shop=%s", shop)
            raise HTTPException(status_code=403, detail="Invalid or expired state parameter")
        await store._client.delete(f"{_STATE_KEY_PREFIX}{state}")
    elif not settings.is_dev:
        # In production, state is mandatory
        raise HTTPException(status_code=403, detail="Missing state parameter")

    # 3. Exchange code for access token
    access_token = await _exchange_code_for_token(shop, code)

    # 4. Store token in Redis (permanent — survives server restarts)
    if store._client:
        await store._client.set(
            f"{_TOKEN_KEY_PREFIX}{shop}",
            json.dumps({"access_token": access_token, "shop": shop}),
        )

    # 5. Register ShopifyAdapter for this shop in the live registry
    registry = get_registry()
    adapter  = ShopifyAdapter(
        shop_domain  = shop,
        access_token = access_token,
        merchant_id  = _shop_to_merchant_id(shop),
    )
    registry.register(adapter)
    logger.info("Shopify OAuth complete: shop=%s platform=%s", shop, adapter.platform_name)

    # 6. Redirect merchant to control panel
    return RedirectResponse(
        url    = f"{settings.app_public_url}/dashboard?shop={shop}&installed=true",
        status_code = 302,
    )


# ── Uninstall webhook ─────────────────────────────────────────────────────────

@router.post("/shopify/webhooks/uninstall")
async def shopify_uninstall(request: Request):
    """
    Shopify sends this when a merchant uninstalls the app.
    Removes the stored token and deregisters the adapter.
    """
    body      = await request.body()
    hmac_val  = request.headers.get("X-Shopify-Hmac-SHA256", "")

    # Verify webhook HMAC
    if not _verify_webhook_hmac(body, hmac_val):
        raise HTTPException(status_code=403, detail="Webhook HMAC invalid")

    try:
        payload = json.loads(body)
        shop    = payload.get("domain", "")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid webhook body")

    # Clean up Redis token
    store = get_store()
    if store._client:
        await store._client.delete(f"{_TOKEN_KEY_PREFIX}{shop}")

    # Deregister adapter
    registry = get_registry()
    platform = f"shopify:{shop}"
    if platform in registry.list_platforms():
        registry._adapters.pop(platform, None)

    logger.info("Shopify uninstall: removed shop=%s", shop)
    return {"ok": True}


# ── Startup helper ────────────────────────────────────────────────────────────

async def restore_shopify_adapters_from_redis() -> int:
    """
    Called at startup: scan Redis for stored Shopify tokens and re-register adapters.
    This ensures shops stay connected after server restarts.
    Returns the number of shops restored.
    """
    store    = get_store()
    registry = get_registry()
    count    = 0

    if not store._client:
        return 0

    try:
        # Scan for all stored Shopify tokens
        keys = await store._client.keys(f"{_TOKEN_KEY_PREFIX}*")
        for key in keys:
            raw = await store._client.get(key)
            if not raw:
                continue
            data         = json.loads(raw)
            shop         = data.get("shop", "")
            access_token = data.get("access_token", "")
            if shop and access_token:
                adapter = ShopifyAdapter(
                    shop_domain  = shop,
                    access_token = access_token,
                    merchant_id  = _shop_to_merchant_id(shop),
                )
                registry.register(adapter)
                count += 1
                logger.info("Restored Shopify adapter: shop=%s", shop)
    except Exception as exc:
        logger.error("Error restoring Shopify adapters: %s", exc)

    return count


# ── Private helpers ───────────────────────────────────────────────────────────

async def _exchange_code_for_token(shop: str, code: str) -> str:
    """POST to Shopify token exchange endpoint. Returns the access token."""
    url = f"https://{shop}/admin/oauth/access_token"
    payload = {
        "client_id":     settings.shopify_api_key,
        "client_secret": settings.shopify_api_secret,
        "code":          code,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code != 200:
            logger.error("Shopify token exchange failed: %s %s", resp.status_code, resp.text)
            raise HTTPException(status_code=502, detail="Token exchange with Shopify failed")
        return resp.json()["access_token"]


def _verify_shopify_hmac(params: dict[str, str], hmac_value: str) -> bool:
    """
    Verify Shopify OAuth callback HMAC.
    Remove 'hmac' from params, sort remaining, compute HMAC-SHA256.
    """
    if not settings.shopify_api_secret or not hmac_value:
        return settings.is_dev  # Skip in dev if not configured

    filtered = {k: v for k, v in params.items() if k != "hmac"}
    message  = "&".join(f"{k}={v}" for k, v in sorted(filtered.items()))
    digest   = hmac.new(
        settings.shopify_api_secret.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(digest, hmac_value)


def _verify_webhook_hmac(body: bytes, hmac_value: str) -> bool:
    """Verify Shopify webhook HMAC-SHA256 against request body."""
    if not settings.shopify_api_secret or not hmac_value:
        return settings.is_dev

    import base64
    digest = hmac.new(
        settings.shopify_api_secret.encode(),
        body,
        hashlib.sha256,
    ).digest()
    computed = base64.b64encode(digest).decode()
    return hmac.compare_digest(computed, hmac_value)


def _clean_shop_domain(shop: str) -> str:
    """Normalise shop domain: strip protocol and trailing slashes."""
    shop = shop.strip().lower()
    shop = shop.removeprefix("https://").removeprefix("http://")
    shop = shop.rstrip("/")
    return shop


def _is_valid_shop_domain(shop: str) -> bool:
    """Shopify shop domains must end with .myshopify.com and contain no path."""
    import re
    return bool(re.match(r"^[a-z0-9][a-z0-9\-]*\.myshopify\.com$", shop))


def _shop_to_merchant_id(shop: str) -> str:
    """Convert shop domain to a stable merchant_id slug."""
    return shop.replace(".myshopify.com", "").replace(".", "-").replace("_", "-")
