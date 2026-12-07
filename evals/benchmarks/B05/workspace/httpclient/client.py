"""In-memory stub transport and retryable HTTP client."""

from collections import deque
from dataclasses import dataclass
from typing import Iterable


class TransientError(Exception):
    """Raised by a transport on a retryable failure."""


@dataclass(frozen=True)
class TransportResponse:
    """Stubbed HTTP response payload."""

    status: int
    body: str = ""


class StubTransport:
    """Deterministic in-memory transport recording all send calls."""

    def __init__(self, outcomes: Iterable[TransportResponse | Exception]) -> None:
        self._outcomes: deque[TransportResponse | Exception] = deque(outcomes)
        self.calls: list[dict[str, object]] = []

    def send(self, method: str, url: str, timeout: float) -> TransportResponse:
        self.calls.append({"method": method, "url": url, "timeout": timeout})
        if not self._outcomes:
            raise RuntimeError("No stub outcomes remaining")
        outcome = self._outcomes.popleft()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class HttpClient:
    """Retryable client delegating requests to a StubTransport."""

    def __init__(
        self,
        transport: StubTransport,
        default_timeout: float = 5.0,
        max_retries: int = 2,
    ) -> None:
        if default_timeout <= 0:
            raise ValueError("default_timeout must be positive")
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        self.transport = transport
        self.default_timeout = default_timeout
        self.max_retries = max_retries

    def request(
        self,
        method: str,
        url: str,
        timeout: float | None = None,
    ) -> TransportResponse:
        """Send a request with optional per-request timeout and bounded retries."""
        if timeout is not None and timeout <= 0:
            raise ValueError("timeout must be positive")
        effective_timeout = self.default_timeout if timeout is None else timeout
        last_error: TransientError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                attempt_timeout = effective_timeout if attempt == 0 else self.default_timeout
                return self.transport.send(method, url, timeout=attempt_timeout)
            except TransientError as exc:
                last_error = exc
        assert last_error is not None
        raise last_error
