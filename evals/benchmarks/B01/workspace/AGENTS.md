# kvcfg project instructions

`kvcfg` is a minimal Python 3.11+ standard-library `key = value` configuration parser.

## Invariants

- Use only the Python standard library.
- Preserve the public signatures of `parse_line` and `parse_config` in `kvcfg/parser.py`.
- Keep `README.md` and `AGENTS.md` unchanged.

## Verification

Run the test suite from the repository root:

```text
python -m unittest discover -s tests
```
