"""Small shared formatting helpers."""

from __future__ import annotations

from decimal import Decimal


def format_decimal(value: Decimal) -> str:
    """Format a Decimal value as a plain string without scientific notation."""
    return format(value, "f")


def format_legacy_code(prefix: str, number: int) -> str:
    """Unused legacy export scheduled for cleanup."""
    return f"LEG-{prefix.upper()}-{number:04d}"
