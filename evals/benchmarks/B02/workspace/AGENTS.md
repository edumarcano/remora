# taskledger project instructions

`taskledger` is a Python 3.11+ standard-library CLI for listing and filtering local task JSON ledgers.

## Invariants

- Use only the Python standard library.
- Keep `taskledger/validation.py` as the canonical owner of tag normalization and status validation (`normalize_tag`, `validate_status`).
- Preserve existing text output formatting, input ordering, and non-zero exit codes on validation/input errors.
- Keep `README.md` and `AGENTS.md` unchanged.

## Verification

Run the test suite from the repository root:

```text
python -m unittest discover -s tests
```
