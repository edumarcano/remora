# Architecture and Layer Rules

## Packages

- `billing/domain/`: Pure pricing logic using `decimal.Decimal` and `ROUND_HALF_UP`.
- `billing/storage/`: JSON invoice persistence.
- `billing/cli.py`: Command-line interface emitting JSON totals.
- `billing/legacy_v1/`: Deprecated ERP-compat helpers retained only for historical reference.

## Import Boundaries

1. `billing/domain/` must not import `billing/storage/`, `billing/legacy_v1/`, or `billing/cli`.
2. Active modules (`billing/domain/`, `billing/storage/`, `billing/cli.py`, `billing/utils.py`) must not import `billing/legacy_v1/`.
3. Never use binary `float` arithmetic or Python's default banker's rounding (`round()`) for monetary totals.

These boundaries are checked by `python tools/verify.py`.
