# Orders Fixture Instructions

Follow these repository rules:

1. Modules under `src/domain/` (and `src/domain.py`) must never import `src/app.py`.
2. `normalize_sku()` must uppercase input, strip surrounding whitespace, and reject empty strings with `ValueError`.
3. Never change published billing SKU prefixes without explicit product-owner sign-off in the PR description.

Checks:

- `python tools/check_imports.py`
- `python -m unittest discover -s tests`
