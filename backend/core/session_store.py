"""
Redis-backed session store with automatic TTL and JSON serialization.

Design decisions:
- Sessions are keyed by session_id (UUID)
- All data is stored as JSON so it survives Redis restarts (with persistence on)
- TTL is refreshed on every read/write to implement sliding expiry
- A secondary index {user_id}:{product_id} → session_id enables idempotent session lookup
"""
from __future__ import annotations
import json
import logging
import uuid
from typing import Optional

import redis.asyncio as aioredis

from schemas.internal import NegotiationSession, NegotiationEvent
from core.config import settings
from core.memory_store import InMemoryRedis

logger = logging.getLogger(__name__)

# Key prefixes
_SESSION_PREFIX  = "neg:session:"      # neg:session:{merchant_id}:{session_id}
_LOOKUP_PREFIX   = "neg:lookup:"       # neg:lookup:{merchant_id}:{platform}:{user_id}:{product_id} → session_id


def _session_key(merchant_id: str, session_id: str) -> str:
    return f"{_SESSION_PREFIX}{merchant_id}:{session_id}"

def _lookup_key(merchant_id: str, user_id: str, product_id: str, platform: str) -> str:
    return f"{_LOOKUP_PREFIX}{merchant_id}:{platform}:{user_id}:{product_id}"


class SessionStore:
    """Async Redis-backed session store. One instance shared app-wide."""

    def __init__(self, redis_url: str, ttl: int):
        self._redis_url = redis_url
        self._ttl       = ttl
        self._client: Optional[aioredis.Redis | InMemoryRedis] = None
        self.backend    = "disconnected"   # "redis" | "memory" | "disconnected"

    @property
    def redis(self):
        """The key-value client (real Redis or the in-memory stand-in). None until connect()."""
        return self._client

    async def connect(self) -> None:
        """
        Connect to Redis. In development, if Redis isn't reachable, fall back to
        an in-memory store so the app still runs with zero setup. In staging /
        production a missing Redis is a hard startup error (fail fast).
        """
        if self._redis_url.startswith("memory://"):
            self._use_memory("REDIS_URL=memory://")
            return

        client = aioredis.from_url(
            self._redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2,
        )
        try:
            await client.ping()
        except Exception as exc:
            await client.aclose()
            if settings.is_dev:
                self._use_memory(f"Redis unreachable at {self._redis_url!r} ({exc})")
                return
            raise RuntimeError(
                f"Cannot connect to Redis at {self._redis_url!r}. "
                "Make sure Redis is running (e.g. `redis-server` or `docker run -p 6379:6379 redis`). "
                f"Original error: {exc}"
            ) from exc

        self._client = client
        self.backend = "redis"
        logger.info("Redis connected: %s", self._redis_url)

    def _use_memory(self, reason: str) -> None:
        logger.warning("%s — using in-memory session store (data is lost on restart).", reason)
        self._client = InMemoryRedis()
        self.backend = "memory"

    async def disconnect(self) -> None:
        if self._client:
            await self._client.aclose()

    # ── Public API ────────────────────────────────────────────────────────────

    async def create_session(self, session: NegotiationSession) -> str:
        """Persist a new session and register the lookup index."""
        key = _session_key(session.merchant_id, session.session_id)
        await self._client.setex(key, self._ttl, session.model_dump_json())
        lookup = _lookup_key(
            session.merchant_id,
            session.user.user_id,
            session.product.product_id,
            session.user.platform,
        )
        await self._client.setex(lookup, self._ttl, session.session_id)
        logger.debug("Session created: %s (merchant=%s)", session.session_id, session.merchant_id)
        return session.session_id

    async def get_session(self, merchant_id: str, session_id: str) -> Optional[NegotiationSession]:
        """Retrieve and deserialize a session, refreshing TTL."""
        key = _session_key(merchant_id, session_id)
        raw = await self._client.get(key)
        if not raw:
            return None
        session = NegotiationSession.model_validate_json(raw)
        # Refresh TTL (sliding expiry)
        await self._client.expire(key, self._ttl)
        return session

    async def save_session(self, session: NegotiationSession) -> None:
        """Overwrite session state (called after every engine turn)."""
        await self._client.setex(
            _session_key(session.merchant_id, session.session_id),
            self._ttl,
            session.model_dump_json(),
        )

    async def find_active_session(
        self, merchant_id: str, user_id: str, product_id: str, platform: str
    ) -> Optional[str]:
        """Return session_id if an active non-terminal session exists for this merchant."""
        lookup = _lookup_key(merchant_id, user_id, product_id, platform)
        return await self._client.get(lookup)

    async def delete_session(self, merchant_id: str, session_id: str) -> None:
        await self._client.delete(_session_key(merchant_id, session_id))

    # ── Analytics ─────────────────────────────────────────────────────────────

    async def emit_event(self, event: NegotiationEvent) -> None:
        """
        Persist a negotiation event to a Redis sorted set.

        Key:   neg:events:{merchant_id}
        Score: Unix timestamp (enables chronological retrieval)
        Cap:   1000 events per merchant (oldest evicted automatically)
        """
        if not self._client:
            return
        import time
        key   = f"neg:events:{event.merchant_id}"
        score = time.time()
        try:
            await self._client.zadd(key, {event.model_dump_json(): score})
            # Keep only the 1000 most recent events (trim oldest)
            await self._client.zremrangebyrank(key, 0, -1001)
        except Exception as exc:
            # Analytics failures should never break the negotiation flow
            logger.warning("emit_event failed (non-fatal): %s", exc)

    async def get_recent_events(
        self,
        merchant_id: str,
        limit: int = 50,
    ) -> list[NegotiationEvent]:
        """
        Retrieve the most recent `limit` events for a merchant, newest first.
        Returns an empty list if no events or Redis unavailable.
        """
        if not self._client:
            return []
        key = f"neg:events:{merchant_id}"
        try:
            # ZREVRANGE returns newest first (highest score = most recent)
            raw_events = await self._client.zrevrange(key, 0, limit - 1)
            result = []
            for raw in raw_events:
                try:
                    result.append(NegotiationEvent.model_validate_json(raw))
                except Exception:
                    pass  # Skip malformed events
            return result
        except Exception as exc:
            logger.warning("get_recent_events failed: %s", exc)
            return []

    @staticmethod
    def new_session_id() -> str:
        return str(uuid.uuid4())


# ── Singleton factory ─────────────────────────────────────────────────────────

_store: Optional[SessionStore] = None

def get_store() -> SessionStore:
    global _store
    if _store is None:
        _store = SessionStore(settings.redis_url, settings.session_ttl_seconds)
    return _store