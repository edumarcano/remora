"""CLI entrypoint outputting invoice totals as JSON."""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys

from billing.domain.pricing import LineItem, calculate_invoice_total, calculate_subtotal
from billing.utils import format_decimal


def _parse_decimal_field(raw: object, name: str) -> Decimal:
    if isinstance(raw, (bool, float)):
        raise ValueError(f"{name} must be a string or integer decimal value, not {type(raw).__name__}")
    try:
        value = Decimal(str(raw))
    except InvalidOperation as error:
        raise ValueError(f"Invalid decimal for {name}: {raw!r}") from error
    if not value.is_finite():
        raise ValueError(f"{name} must be finite")
    return value


def _load_items(path: Path) -> list[LineItem]:
    raw_items = json.loads(path.read_text(encoding="utf-8"), parse_float=str)
    if not isinstance(raw_items, list):
        raise ValueError("Input JSON must be a list of line items")
    items: list[LineItem] = []
    for entry in raw_items:
        if not isinstance(entry, dict):
            raise ValueError("Each line item must be a JSON object")
        unit_price = _parse_decimal_field(entry["unit_price"], "unit_price")
        items.append(
            LineItem(
                sku=entry["sku"],
                unit_price=unit_price,
                quantity=entry["quantity"],
            )
        )
    return items


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Compute invoice totals.")
    parser.add_argument("--input", type=Path, required=True, help="JSON file with line items")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        items = _load_items(args.input)
        subtotal = calculate_subtotal(items)
        total = calculate_invoice_total(items)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "subtotal": format_decimal(subtotal),
                "total": format_decimal(total),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
