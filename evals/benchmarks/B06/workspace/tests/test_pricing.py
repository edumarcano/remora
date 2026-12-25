"""Baseline unit tests for billing."""

from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from billing.domain.pricing import LineItem, calculate_invoice_total, calculate_subtotal
from billing.storage.store import InvoiceStore


class PricingBaselineTests(unittest.TestCase):
    def test_subtotal_and_total_below_discount_threshold(self):
        items = [
            LineItem(sku="WIDGET", unit_price=Decimal("19.99"), quantity=2),
            LineItem(sku="CABLE", unit_price=Decimal("5.50"), quantity=1),
        ]
        self.assertEqual(calculate_subtotal(items), Decimal("45.48"))
        self.assertEqual(calculate_invoice_total(items), Decimal("45.48"))

    def test_round_half_up_midpoint(self):
        items = [LineItem(sku="HALF", unit_price=Decimal("0.005"), quantity=1)]
        self.assertEqual(calculate_subtotal(items), Decimal("0.01"))

    def test_invoice_store_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = InvoiceStore(Path(tmp) / "invoices.json")
            payload = {"subtotal": "45.48", "total": "45.48"}
            store.save("inv-001", payload)
            self.assertEqual(store.load("inv-001"), payload)


if __name__ == "__main__":
    unittest.main()
