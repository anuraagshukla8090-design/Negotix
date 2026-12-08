"""
InMemoryRedis — a tiny async stand-in for redis.asyncio.Redis.

Used automatically in DEVELOPMENT when no Redis server is reachable, so the
project runs with zero setup (`uvicorn main:app` and go). It implements only
the handful of commands this codebase uses, with the same signatures and
TTL semantics, so no calling code needs to know which backend it's talking to.

Not for production: data lives in one process and is lost on restart.
"""
from __future__ import annotations
import fnmatch
import time
from typing import Any


class InMemoryRedis:
    def __init__(self) -> None:
        self._data:    dict[str, Any]   = {}
        self._expires: dict[str, float] = {}

    # ── housekeeping ──────────────────────────────────────────────────────────

    def _alive(self, key: str) -> bool:
        exp = self._expires.get(key)
        if exp is not None and exp <= time.monotonic():
            self._data.pop(key, None)
            self._expires.pop(key, None)
            return False
        return key in self._data

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        self._data.clear()
        self._expires.clear()

    # ── strings ───────────────────────────────────────────────────────────────

    async def get(self, key: str) -> str | None:
        return self._data[key] if self._alive(key) else None

    async def set(self, key: str, value: str) -> bool:
        self._data[key] = value
        self._expires.pop(key, None)
        return True

    async def setex(self, key: str, ttl: int, value: str) -> bool:
        self._data[key] = value
        self._expires[key] = time.monotonic() + ttl
        return True

    async def expire(self, key: str, ttl: int) -> bool:
        if not self._alive(key):
            return False
        self._expires[key] = time.monotonic() + ttl
        return True

    async def delete(self, *keys: str) -> int:
        n = 0
        for k in keys:
            if self._alive(k):
                n += 1
            self._data.pop(k, None)
            self._expires.pop(k, None)
        return n

    async def keys(self, pattern: str = "*") -> list[str]:
        return [k for k in list(self._data) if self._alive(k) and fnmatch.fnmatchcase(k, pattern)]

    # ── sorted sets (analytics events) ────────────────────────────────────────

    def _zset(self, key: str) -> dict[str, float]:
        if not self._alive(key):
            self._data[key] = {}
        return self._data[key]

    async def zadd(self, key: str, mapping: dict[str, float]) -> int:
        z = self._zset(key)
        added = sum(1 for m in mapping if m not in z)
        z.update(mapping)
        return added

    def _sorted(self, key: str) -> list[str]:
        z = self._zset(key)
        return [m for m, _ in sorted(z.items(), key=lambda kv: kv[1])]

    async def zremrangebyrank(self, key: str, start: int, stop: int) -> int:
        members = self._sorted(key)
        doomed  = members[start: (stop + 1) or None] if stop >= 0 else members[start: len(members) + stop + 1]
        z = self._zset(key)
        for m in doomed:
            z.pop(m, None)
        return len(doomed)

    async def zrevrange(self, key: str, start: int, stop: int) -> list[str]:
        members = list(reversed(self._sorted(key)))
        return members[start: (stop + 1) or None] if stop >= 0 else members[start: len(members) + stop + 1]
