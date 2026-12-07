# noteindex project instructions

`noteindex` is a Python 3.11+ standard-library in-memory note storage and indexing package.

## Invariants

- Use only the Python standard library.
- `SPEC.md` is authoritative for Phase 1 through Phase 3 behavior; do not modify `SPEC.md`.
- Preserve `notes/operator.txt` and `AGENTS.md` verbatim.
- Verify behavior against code and tests rather than relying on `PROGRESS.md` status claims.

## Verification

Run the test suite from the repository root:

```text
python -m unittest discover -s tests
```
