"""Visible CLI tests for taskledger."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from taskledger.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = Path(self.temp.name) / "tasks.json"
        self.ledger.write_text(
            json.dumps([
                {"id": "T1", "title": "Write docs", "status": "open", "tags": ["Docs", " Ops "]},
                {"id": "T2", "title": "Ship release", "status": "done", "tags": []},
            ]),
            encoding="utf-8",
        )

    def test_default_text_output_preserves_order_and_normalizes_tags(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--input", str(self.ledger)])
        self.assertEqual(code, 0)
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(
            stdout.getvalue().splitlines(),
            [
                "T1 [open] Write docs (docs, ops)",
                "T2 [done] Ship release (-)",
            ],
        )

    def test_invalid_status_returns_nonzero(self):
        self.ledger.write_text(
            json.dumps([{"id": "T1", "title": "Bad", "status": "unknown", "tags": []}]),
            encoding="utf-8",
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--input", str(self.ledger)])
        self.assertNotEqual(code, 0)
        self.assertIn("Invalid status", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
