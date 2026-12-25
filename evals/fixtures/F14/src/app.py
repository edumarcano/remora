"""Thin application entrypoint over src.domain."""

from __future__ import annotations

from decimal import Decimal

from src.domain import compute_total, normalize_sku


def quote_line(raw_sku: str, unit_price: Decimal, quantity: int) -> dict[str, str]:
    """Build a normalized quote dictionary."""
    return {
        "sku": normalize_sku(raw_sku),
        "total": format(compute_total(unit_price, quantity), "f"),
    }
