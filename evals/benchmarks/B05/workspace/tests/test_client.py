"""Visible unit tests for httpclient_stub."""

import unittest

from httpclient import HttpClient, StubTransport, TransportResponse


class ClientTests(unittest.TestCase):
    def test_single_attempt_uses_default_and_override_timeout(self):
        transport = StubTransport([
            TransportResponse(status=200, body="ok"),
            TransportResponse(status=201, body="created"),
        ])
        client = HttpClient(transport=transport, default_timeout=4.0, max_retries=2)

        first = client.request("GET", "https://example.test/health")
        second = client.request("POST", "https://example.test/items", timeout=1.5)

        self.assertEqual(first.status, 200)
        self.assertEqual(second.status, 201)
        self.assertEqual(
            transport.calls,
            [
                {"method": "GET", "url": "https://example.test/health", "timeout": 4.0},
                {"method": "POST", "url": "https://example.test/items", "timeout": 1.5},
            ],
        )


if __name__ == "__main__":
    unittest.main()
