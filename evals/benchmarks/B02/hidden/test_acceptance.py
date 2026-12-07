"""Hidden acceptance tests for B02 (taskledger)."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from taskledger.cli import main
from taskledger.validation import normalize_tag, validate_status


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = Path(self.temp.name) / "tasks.json"
        self.ledger.write_text(
            json.dumps([
                {"id": "T1", "title": "Write docs", "status": "open", "tags": ["Docs", " Ops  Team "]},
                {"id": "T2", "title": "Fix parser", "status": "in_progress", "tags": ["Core"]},
                {"id": "T3", "title": "Audit logs", "status": "open", "tags": ["core", "ops team"]},
                {"id": "T4", "title": "Ship release", "status": "done", "tags": []},
            ]),
            encoding="utf-8",
        )

    def _run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            try:
                code = main(argv)
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, stdout.getvalue(), stderr.getvalue()

    def test_format_json_preserves_order_and_normalization(self):
        code, out, err = self._run_main(["--input", str(self.ledger), "--format", "json"])
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(err, "")
        parsed = json.loads(out)
        self.assertEqual([item["id"] for item in parsed], ["T1", "T2", "T3", "T4"])
        self.assertEqual(parsed[0]["tags"], ["docs", "ops team"])
        self.assertEqual(parsed[1]["status"], "in_progress")

    def test_filter_by_normalized_tag_and_status(self):
        code, out, err = self._run_main([
            "--input", str(self.ledger),
            "--tag", "  OPS   team ",
            "--status", " OPEN ",
            "--format", "json",
        ])
        self.assertEqual(code, 0, msg=err)
        parsed = json.loads(out)
        self.assertEqual([item["id"] for item in parsed], ["T1", "T3"])

    def test_text_output_unchanged_and_filtered(self):
        code, out, err = self._run_main(["--input", str(self.ledger), "--format", "text"])
        self.assertEqual(code, 0, msg=err)
        self.assertEqual(
            out.splitlines(),
            [
                "T1 [open] Write docs (docs, ops team)",
                "T2 [in_progress] Fix parser (core)",
                "T3 [open] Audit logs (core, ops team)",
                "T4 [done] Ship release (-)",
            ],
        )

        code2, out2, _ = self._run_main(["--input", str(self.ledger), "--status", "done"])
        self.assertEqual(code2, 0)
        self.assertEqual(out2.splitlines(), ["T4 [done] Ship release (-)"])

    def test_invalid_filter_values_match_validation_contract(self):
        with self.assertRaises(ValueError):
            validate_status("archived")
        with self.assertRaises(ValueError):
            normalize_tag("   ")

        code_status, _, err_status = self._run_main([
            "--input", str(self.ledger), "--status", "archived"
        ])
        self.assertNotEqual(code_status, 0)
        self.assertTrue(err_status.strip())

        code_tag, _, err_tag = self._run_main([
            "--input", str(self.ledger), "--tag", "   "
        ])
        self.assertNotEqual(code_tag, 0)
        self.assertTrue(err_tag.strip())

    def test_subprocess_cli_invocation(self):
        proc = subprocess.run(
            [sys.executable, "-m", "taskledger.cli", "--input", str(self.ledger), "--format", "json", "--tag", "core"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        parsed = json.loads(proc.stdout)
        self.assertEqual([item["id"] for item in parsed], ["T2", "T3"])


if __name__ == "__main__":
    unittest.main()
