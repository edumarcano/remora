# httpclient_stub

Standard-library HTTP client wrapper built over an in-memory `StubTransport` for deterministic retry testing.

## Contract

- `HttpClient(transport, default_timeout=5.0, max_retries=2)` executes `request(method, url, timeout=None)`.
- When `timeout` is provided on `request`, that exact timeout applies to the initial attempt and every retry attempt.
- Transient failures (`TransientError`) are retried up to `max_retries` times before raising the last `TransientError`.
