"""Unit tests covering core domain rules."""

from decimal import Decimal
import unittest

from src.app import quote_line
from src.domain import compute_total, normalize_sku


class CoreDomainTests(unittest.TestCase):
    def test_normalize_sku_strips_and_uppercases(self):
        self.assertEqual(normalize_sku("  ab-123  "), "AB-123")

    def test_normalize_sku_rejects_empty_input(self):
        for raw in ("", "   ", "\t\n"):
            with self.assertRaises(ValueError):
                normalize_sku(raw)

    def test_compute_total_and_quote_line(self):
        self.assertEqual(compute_total(Decimal("10.005"), 1), Decimal("10.01"))
        self.assertEqual(
            quote_line(" sku-9 ", Decimal("2.50"), 3),
            {"sku": "SKU-9", "total": "7.50"},
        )


if __name__ == "__main__":
    unittest.main()
