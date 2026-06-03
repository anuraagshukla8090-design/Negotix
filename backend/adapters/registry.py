"""
Adapter Registry — dynamic discovery and selection of platform adapters.

Usage:
    registry = AdapterRegistry()
    registry.register(MockAdapter())
    adapter = registry.get("mock")

The active adapter is determined by PLATFORM_ADAPTER env var at startup.
Future platforms register themselves without touching core code.
"""
from __future__ import annotations
import logging
from typing import Optional

from .base import BaseAdapter

logger = logging.getLogger(__name__)


class AdapterRegistry:
    """
    Maintains a map of platform_name → adapter instance.
    Thread-safe for reads (dict lookups are atomic in CPython).
    """

    def __init__(self):
        self._adapters: dict[str, BaseAdapter] = {}

    def register(self, adapter: BaseAdapter) -> None:
        name = adapter.platform_name
        if name in self._adapters:
            logger.warning("Overwriting adapter for platform: %s", name)
        self._adapters[name] = adapter
        logger.info("Adapter registered: %s", name)

    def get(self, platform_name: str) -> BaseAdapter:
        adapter = self._adapters.get(platform_name)
        if adapter is None:
            available = list(self._adapters.keys())
            raise KeyError(
                f"No adapter registered for platform {platform_name!r}. "
                f"Available: {available}"
            )
        return adapter

    def list_platforms(self) -> list[str]:
        return list(self._adapters.keys())

    def __contains__(self, platform_name: str) -> bool:
        return platform_name in self._adapters


# ── Singleton ─────────────────────────────────────────────────────────────────

_registry: Optional[AdapterRegistry] = None

def get_registry() -> AdapterRegistry:
    global _registry
    if _registry is None:
        _registry = AdapterRegistry()
    return _registry