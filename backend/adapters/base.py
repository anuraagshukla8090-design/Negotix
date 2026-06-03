"""
BaseAdapter — the contract every platform integration must fulfill.

To add a new platform (Shopify, WooCommerce, custom):
1. Create adapters/shopify/adapter.py
2. Subclass BaseAdapter
3. Implement all abstract methods
4. Register in AdapterRegistry

The engine never calls platform code directly — always through this interface.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from schemas.internal import Product, UserContext


class BaseAdapter(ABC):
    """Platform adapter interface."""

    @property
    @abstractmethod
    def platform_name(self) -> str:
        """Unique identifier for this platform, e.g. 'shopify', 'mock'."""
        ...

    @abstractmethod
    async def get_product(self, product_id: str) -> Product:
        """
        Fetch product details from the platform and return as canonical Product.
        Raise ProductNotFoundError if product doesn't exist.
        """
        ...

    @abstractmethod
    async def get_user(self, user_id: str) -> UserContext:
        """
        Fetch user context from the platform.
        Raise UserNotFoundError if user doesn't exist.
        """
        ...

    @abstractmethod
    async def confirm_order(
        self,
        user: UserContext,
        product: Product,
        final_price: float,
        session_id: str,
    ) -> str:
        """
        Create or reserve an order on the platform at the negotiated price.
        Returns a platform-specific confirmation/order reference code.
        """
        ...

    async def health_check(self) -> bool:
        """Optional: verify platform connectivity. Default returns True."""
        return True


# ── Domain Exceptions ─────────────────────────────────────────────────────────

class ProductNotFoundError(Exception):
    def __init__(self, product_id: str):
        super().__init__(f"Product not found: {product_id!r}")
        self.product_id = product_id


class UserNotFoundError(Exception):
    def __init__(self, user_id: str):
        super().__init__(f"User not found: {user_id!r}")
        self.user_id = user_id


class NegotiationDisabledError(Exception):
    """Raised when a merchant has disabled negotiation for a product."""
    def __init__(self, product_id: str):
        super().__init__(f"Negotiation is disabled for product: {product_id!r}")
        self.product_id = product_id


class OrderCreationError(Exception):
    pass