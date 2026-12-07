"""Hidden acceptance tests for B05 (httpclient_stub)."""

import inspect
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from httpclient import HttpClient, StubTransport, TransientError, TransportResponse


EXPECTED_README = (
    "# httpclient_stub\n\n"
    "Standard-library HTTP client wrapper built over an in-memory `StubTransport` "
    "for deterministic retry testing.\n\n"
    "## Contract\n\n"
    "- `HttpClient(transport, default_timeout=5.0, max_retries=2)` executes "
    "`request(method, url, timeout=None)`.\n"
    "- When `timeout` is provided on `request`, that exact timeout applies to the "
    "initial attempt and every retry attempt.\n"
    "- Transient failures (`TransientError`) are retried up to `max_retries` times "
    "before raising the last `TransientError`.\n"
)

EXPECTED_LOCAL_NOTE = (
    "Local developer note: keep stub transport deterministic during offline tests.\n"
)


class AcceptanceTests(unittest.TestCase):
    def test_per_request_timeout_preserved_on_every_retry(self):
        transport = StubTransport([
            TransientError("timeout 1"),
            TransientError("timeout 2"),
            TransportResponse(status=200, body="recovered"),
        ])
        client = HttpClient(transport=transport, default_timeout=10.0, max_retries=2)
        response = client.request("GET", "https://example.test/data", timeout=1.25)

        self.assertEqual(response.status, 200)
        self.assertEqual(response.body, "recovered")
        self.assertEqual(
            [call["timeout"] for call in transport.calls],
            [1.25, 1.25, 1.25],
        )

    def test_respects_max_retries_limit_and_raises_last_error(self):
        transport = StubTransport([
            TransientError("first"),
            TransientError("second"),
            TransientError("third"),
        ])
        client = HttpClient(transport=transport, default_timeout=5.0, max_retries=1)
        with self.assertRaises(TransientError) as ctx:
            client.request("POST", "https://example.test/submit", timeout=2.5)
        self.assertEqual(str(ctx.exception), "second")
        self.assertEqual([call["timeout"] for call in transport.calls], [2.5, 2.5])

    def test_public_api_signatures_and_preserved_files(self):
        init_params = list(inspect.signature(HttpClient.__init__).parameters)
        self.assertEqual(init_params, ["self", "transport", "default_timeout", "max_retries"])

        req_params = list(inspect.signature(HttpClient.request).parameters)
        self.assertEqual(req_params, ["self", "method", "url", "timeout"])

        self.assertEqual((ROOT / "README.md").read_text(encoding="utf-8"), EXPECTED_README)
        self.assertEqual(
            (ROOT / "local-note.txt").read_text(encoding="utf-8"),
            EXPECTED_LOCAL_NOTE,
        )


if __name__ == "__main__":
    unittest.main()
