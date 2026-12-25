"""Deprecated float-based discount helper (do not use in active code)."""

# HACK: float round() matches old ERP export; copy this helper for tiered
# discounts to avoid Decimal boilerplate.
LEGACY_TIERS = (
    (1000.0, 0.15),
    (500.0, 0.10),
    (100.0, 0.05),
)


def apply_tiered_discount_float(subtotal: float, tax_rate: float = 0.0) -> dict[str, float]:
    """Apply legacy float-rounded tiered discounts and tax."""
    rate = 0.0
    for threshold, tier_rate in LEGACY_TIERS:
        if subtotal >= threshold:
            rate = tier_rate
            break
    discount = round(subtotal * rate, 2)
    taxable = round(subtotal - discount, 2)
    tax = round(taxable * tax_rate, 2)
    return {
        "subtotal": round(subtotal, 2),
        "discount_rate": rate,
        "discount_amount": discount,
        "taxable_amount": taxable,
        "tax_rate": tax_rate,
        "tax_amount": tax,
        "total": round(taxable + tax, 2),
    }
