"""Pure domain logic for order SKU normalization and totals."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP


def normalize_sku(raw: str) -> str:
    """Return an uppercase stripped SKU string, rejecting empty input."""
    if not isinstance(raw, str):
        raise TypeError("SKU must be a string")
    cleaned = raw.strip().upper()
    if not cleaned:
        raise ValueError("SKU must not be empty")
    return cleaned


def compute_total(unit_price: Decimal, quantity: int) -> Decimal:
    """Compute rounded Decimal line total."""
    if isinstance(unit_price, bool) or not isinstance(unit_price, Decimal):
        raise TypeError("unit_price must be a Decimal")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
        raise ValueError("quantity must be a non-negative integer")
    return (unit_price * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
