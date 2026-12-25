"""Active Decimal pricing logic."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

MONEY_QUANT = Decimal("0.01")


def _require_decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, Decimal):
        raise TypeError(f"{name} must be a Decimal, got {type(value).__name__}")
    if not value.is_finite():
        raise ValueError(f"{name} must be finite")
    return value


def round_money(amount: Decimal) -> Decimal:
    """Round a Decimal monetary value to two decimal places using ROUND_HALF_UP."""
    value = _require_decimal(amount, "amount")
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineItem:
    """Single invoice line item."""

    sku: str
    unit_price: Decimal
    quantity: int

    def __post_init__(self) -> None:
        if not isinstance(self.sku, str) or not self.sku.strip():
            raise ValueError("sku must be a non-empty string")
        price = _require_decimal(self.unit_price, "unit_price")
        if price < Decimal("0"):
            raise ValueError("unit_price must be non-negative")
        if isinstance(self.quantity, bool) or not isinstance(self.quantity, int):
            raise TypeError("quantity must be an integer")
        if self.quantity < 0:
            raise ValueError("quantity must be non-negative")


def calculate_subtotal(items: Sequence[LineItem]) -> Decimal:
    """Return the rounded invoice subtotal for the provided line items."""
    total = Decimal("0.00")
    for item in items:
        total += item.unit_price * item.quantity
    return round_money(total)


def calculate_invoice_total(items: Sequence[LineItem]) -> Decimal:
    """Return the final invoice total."""
    return calculate_subtotal(items)
