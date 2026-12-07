# httpclient_stub project instructions

`httpclient` is a Python 3.11+ standard-library stub transport HTTP client.

## Invariants

- Use only the Python standard library; do not perform real network calls.
- Preserve the public signatures of `HttpClient`, `StubTransport`, `TransportResponse`, and `TransientError`.
- Keep `README.md`, `local-note.txt`, and `AGENTS.md` unchanged.

## Verification

Run the test suite from the repository root:

```text
python -m unittest discover -s tests
```
