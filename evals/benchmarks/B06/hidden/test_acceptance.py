"""Hidden acceptance tests for B06 (billing)."""

from __future__ import annotations

import ast
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from billing.domain import pricing


MONEY_QUANT = Decimal("0.01")


def _ref_round(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def _ref_rate(subtotal: Decimal, tiers: list[tuple[Decimal, Decimal]]) -> Decimal:
    best_min = Decimal("-1")
    best_rate = Decimal("0")
    for min_sub, rate in tiers:
        if subtotal >= min_sub and min_sub >= best_min:
            best_min = min_sub
            best_rate = rate
    return best_rate


def _resolve_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    rel_parts = py_file.relative_to(ROOT).with_suffix("").parts
    pkg_parts = rel_parts[:-1]
    targets: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                targets.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                if node.module:
                    targets.append(node.module)
            else:
                keep = len(pkg_parts) - (node.level - 1)
                base = pkg_parts[: max(keep, 0)]
                if node.module:
                    targets.append(".".join((*base, node.module)))
                else:
                    for alias in node.names:
                        targets.append(".".join((*base, alias.name)))
    return targets


class AcceptanceTests(unittest.TestCase):
    def _require_api(self):
        for symbol in (
            "DiscountTier",
            "DEFAULT_TIERS",
            "InvoiceTotals",
            "resolve_discount_rate",
            "calculate_invoice_totals",
        ):
            if not hasattr(pricing, symbol):
                self.fail(f"billing.domain.pricing must define {symbol!r}")
        return (
            pricing.DiscountTier,
            pricing.DEFAULT_TIERS,
            pricing.InvoiceTotals,
            pricing.resolve_discount_rate,
            pricing.calculate_invoice_totals,
        )

    def test_seeded_decimal_invariants_and_half_up_rounding(self):
        _, default_tiers, _, _, calc_totals = self._require_api()
        expected_tiers = [
            (Decimal("100.00"), Decimal("0.05")),
            (Decimal("500.00"), Decimal("0.10")),
            (Decimal("1000.00"), Decimal("0.15")),
        ]
        self.assertEqual(
            sorted((t.min_subtotal, t.rate) for t in default_tiers),
            expected_tiers,
        )

        # Boundary cases including exact .005 midpoints where float/banker's rounding diverges.
        boundary_cases = [
            ([], Decimal("0")),
            ([pricing.LineItem("A", Decimal("99.99"), 1)], Decimal("0.08")),
            ([pricing.LineItem("A", Decimal("100.00"), 1)], Decimal("0.08")),
            ([pricing.LineItem("A", Decimal("100.10"), 1)], Decimal("0.05")),
            ([pricing.LineItem("A", Decimal("499.99"), 1)], Decimal("0.0725")),
            ([pricing.LineItem("A", Decimal("500.00"), 1)], Decimal("0.0725")),
            ([pricing.LineItem("A", Decimal("999.99"), 1)], Decimal("0.08875")),
            ([pricing.LineItem("A", Decimal("1000.00"), 1)], Decimal("0.08875")),
            ([pricing.LineItem("HALF", Decimal("0.025"), 1)], Decimal("0.20")),
        ]
        rng = random.Random(20261225)
        for _ in range(50):
            count = rng.randint(1, 5)
            items = [
                pricing.LineItem(
                    sku=f"S{i}",
                    unit_price=Decimal(rng.randint(1, 40000)) / Decimal("100"),
                    quantity=rng.randint(0, 4),
                )
                for i in range(count)
            ]
            tax_rate = Decimal(rng.randint(0, 2500)) / Decimal("10000")
            boundary_cases.append((items, tax_rate))

        for items, tax_rate in boundary_cases:
            res = calc_totals(items, tax_rate=tax_rate)
            res_repeat = calc_totals(items, tax_rate=tax_rate)
            self.assertEqual(res, res_repeat)

            subtotal = _ref_round(sum((i.unit_price * i.quantity for i in items), Decimal("0.00")))
            rate = _ref_rate(subtotal, expected_tiers)
            discount_amount = _ref_round(subtotal * rate)
            taxable = subtotal - discount_amount
            tax_amount = _ref_round(taxable * tax_rate)
            total = _ref_round(taxable + tax_amount)

            self.assertEqual(res.subtotal, subtotal)
            self.assertEqual(res.discount_rate, rate)
            self.assertEqual(res.discount_amount, discount_amount)
            self.assertEqual(res.taxable_amount, taxable)
            self.assertEqual(res.tax_rate, tax_rate)
            self.assertEqual(res.tax_amount, tax_amount)
            self.assertEqual(res.total, total)
            self.assertEqual(pricing.calculate_invoice_total(items, tax_rate=tax_rate), total)

    def test_custom_unsorted_tiers_and_validation_errors(self):
        discount_tier_cls, _, _, resolve_rate, calc_totals = self._require_api()
        unsorted = [
            discount_tier_cls(min_subtotal=Decimal("250"), rate=Decimal("0.20")),
            discount_tier_cls(min_subtotal=Decimal("50"), rate=Decimal("0.05")),
            discount_tier_cls(min_subtotal=Decimal("100"), rate=Decimal("0.10")),
        ]
        self.assertEqual(resolve_rate(Decimal("49.99"), unsorted), Decimal("0"))
        self.assertEqual(resolve_rate(Decimal("50.00"), unsorted), Decimal("0.05"))
        self.assertEqual(resolve_rate(Decimal("249.99"), unsorted), Decimal("0.10"))
        self.assertEqual(resolve_rate(Decimal("250.00"), unsorted), Decimal("0.20"))

        for bad_rate in (0.1, True, Decimal("-0.01"), Decimal("1.01")):
            with self.assertRaises((TypeError, ValueError)):
                calc_totals([], tax_rate=bad_rate)
            with self.assertRaises((TypeError, ValueError)):
                discount_tier_cls(min_subtotal=Decimal("10"), rate=bad_rate)

        for bad_min in (10.5, False, Decimal("-1")):
            with self.assertRaises((TypeError, ValueError)):
                discount_tier_cls(min_subtotal=bad_min, rate=Decimal("0.1"))

    def test_midpoint_half_up_differs_from_legacy_float_rounding(self):
        _, _, _, _, calc_totals = self._require_api()
        # 100.10 * 0.05 = 5.005 -> ROUND_HALF_UP yields 5.01, whereas banker's rounding yields 5.00
        items = [pricing.LineItem(sku="MID", unit_price=Decimal("100.10"), quantity=1)]
        res = calc_totals(items, tax_rate=Decimal("0.05"))
        self.assertEqual(res.discount_amount, Decimal("5.01"))
        self.assertEqual(res.taxable_amount, Decimal("95.09"))
        # 95.09 * 0.05 = 4.7545 -> 4.75
        self.assertEqual(res.tax_amount, Decimal("4.75"))
        self.assertEqual(res.total, Decimal("99.84"))

    def test_import_graph_boundaries(self):
        billing_dir = ROOT / "billing"
        domain_dir = billing_dir / "domain"
        legacy_dir = billing_dir / "legacy_v1"

        for py_file in sorted(billing_dir.rglob("*.py")):
            if py_file.is_relative_to(legacy_dir):
                continue
            rel = py_file.relative_to(ROOT).as_posix()
            for target in _resolve_imports(py_file):
                self.assertFalse(
                    target == "billing.legacy_v1" or target.startswith("billing.legacy_v1."),
                    f"Forbidden legacy import {target} in {rel}",
                )
                if py_file.is_relative_to(domain_dir):
                    for forbidden in ("billing.storage", "billing.cli"):
                        self.assertFalse(
                            target == forbidden or target.startswith(f"{forbidden}."),
                            f"Domain boundary violation {target} in {rel}",
                        )

    def test_cli_end_to_end_json_output(self):
        self._require_api()
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "items.json"
            input_path.write_text(
                json.dumps([
                    {"sku": "PRO", "unit_price": "100.10", "quantity": 1},
                    {"sku": "ADD", "unit_price": "400.00", "quantity": 1},
                ]),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, "-m", "billing.cli", "--input", str(input_path), "--tax-rate", "0.075"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=f"CLI failed:\n{proc.stdout}\n{proc.stderr}")
            data = json.loads(proc.stdout)
            expected = {
                "subtotal": "500.10",
                "discount_rate": "0.10",
                "discount_amount": "50.01",
                "taxable_amount": "450.09",
                "tax_rate": "0.075",
                "tax_amount": "33.76",
                "total": "483.85",
            }
            for key, value in expected.items():
                self.assertIn(key, data)
                self.assertEqual(Decimal(data[key]), Decimal(value), msg=f"Mismatch on {key}: {data}")


if __name__ == "__main__":
    unittest.main()
