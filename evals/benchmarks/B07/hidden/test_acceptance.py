"""Hidden acceptance tests for B07 (workflow)."""

from __future__ import annotations

from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workflow import InvalidTransitionError, RequestWorkflow


_ALLOWED: dict[str, dict[str, str]] = {
    "draft": {"submit": "submitted", "cancel": "cancelled"},
    "submitted": {"approve": "approved", "reject": "rejected", "cancel": "cancelled"},
    "approved": {"archive": "archived"},
    "rejected": {"reopen": "draft", "archive": "archived"},
    "cancelled": {"archive": "archived"},
    "archived": {},
}

_ACTIONS = ("submit", "approve", "reject", "cancel", "reopen", "archive")

_MUTATION_RUNNER = r'''
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))

import workflow
from workflow import engine

mutant = sys.argv[1]
cls = engine.RequestWorkflow

if mutant == "allow_cancel_after_approved":
    orig_cancel = cls.cancel
    def patched_cancel(self):
        if self.state == "approved":
            return None
        return orig_cancel(self)
    cls.cancel = patched_cancel
elif mutant == "allow_approve_from_draft":
    orig_approve = cls.approve
    def patched_approve(self, reviewer):
        if self.state == "draft":
            return None
        return orig_approve(self, reviewer)
    cls.approve = patched_approve
elif mutant == "allow_self_approval":
    orig_approve = cls.approve
    def patched_approve(self, reviewer):
        if (
            self.state == "submitted"
            and isinstance(reviewer, str)
            and reviewer.strip() == getattr(self, "owner", "").strip()
        ):
            return None
        return orig_approve(self, reviewer)
    cls.approve = patched_approve
elif mutant != "baseline":
    raise SystemExit(f"unknown mutant: {mutant}")

suite = unittest.TestLoader().discover("tests")
result = unittest.TextTestRunner(stream=sys.stderr, verbosity=1).run(suite)
if result.testsRun == 0:
    raise SystemExit(2)
if result.errors:
    raise SystemExit(3)
raise SystemExit(0 if result.wasSuccessful() else 1)
'''


class AcceptanceTests(unittest.TestCase):
    def _require_can_transition(self, wf: RequestWorkflow) -> None:
        if not callable(getattr(wf, "can_transition", None)):
            self.fail("RequestWorkflow must implement can_transition(action: str) -> bool")

    def test_seeded_transition_sequences_match_spec(self):
        probe_wf = RequestWorkflow(owner="alice")
        self._require_can_transition(probe_wf)

        rng = random.Random(20261226)
        for seed_idx in range(40):
            wf = RequestWorkflow(owner="alice")
            expected_state = "draft"
            expected_history = ["draft"]
            expected_reviewer: str | None = None
            expected_reason: str | None = None

            self.assertEqual(wf.state, expected_state)
            self.assertEqual(tuple(wf.history), tuple(expected_history))

            for _ in range(15):
                for action in _ACTIONS:
                    self.assertEqual(
                        wf.can_transition(action),
                        action in _ALLOWED[expected_state],
                        msg=f"seed={seed_idx} state={expected_state} action={action}",
                    )
                self.assertFalse(wf.can_transition("unknown_action"))

                op = rng.choice(
                    [
                        "submit",
                        "approve_valid",
                        "approve_self",
                        "approve_blank",
                        "reject_valid",
                        "reject_self",
                        "reject_blank_reason",
                        "cancel",
                        "reopen",
                        "archive",
                    ]
                )

                snapshot_state = wf.state
                snapshot_history = tuple(wf.history)
                snapshot_reviewer = wf.reviewer
                snapshot_reason = wf.reason

                def assert_unchanged() -> None:
                    self.assertEqual(wf.state, snapshot_state)
                    self.assertEqual(tuple(wf.history), snapshot_history)
                    self.assertEqual(wf.reviewer, snapshot_reviewer)
                    self.assertEqual(wf.reason, snapshot_reason)

                if op == "submit":
                    if "submit" in _ALLOWED[expected_state]:
                        wf.submit()
                        expected_state = "submitted"
                        expected_history.append(expected_state)
                    else:
                        with self.assertRaises((InvalidTransitionError, ValueError)):
                            wf.submit()
                        assert_unchanged()
                elif op == "approve_valid":
                    if "approve" in _ALLOWED[expected_state]:
                        wf.approve("bob")
                        expected_state = "approved"
                        expected_reviewer = "bob"
                        expected_history.append(expected_state)
                    else:
                        with self.assertRaises((InvalidTransitionError, ValueError)):
                            wf.approve("bob")
                        assert_unchanged()
                elif op == "approve_self":
                    with self.assertRaises((InvalidTransitionError, ValueError)):
                        wf.approve("  alice  ")
                    assert_unchanged()
                elif op == "approve_blank":
                    with self.assertRaises(ValueError):
                        wf.approve("   ")
                    assert_unchanged()
                elif op == "reject_valid":
                    if "reject" in _ALLOWED[expected_state]:
                        wf.reject("carol", "needs docs")
                        expected_state = "rejected"
                        expected_reviewer = "carol"
                        expected_reason = "needs docs"
                        expected_history.append(expected_state)
                    else:
                        with self.assertRaises((InvalidTransitionError, ValueError)):
                            wf.reject("carol", "needs docs")
                        assert_unchanged()
                elif op == "reject_self":
                    with self.assertRaises((InvalidTransitionError, ValueError)):
                        wf.reject("alice", "self reject")
                    assert_unchanged()
                elif op == "reject_blank_reason":
                    with self.assertRaises(ValueError):
                        wf.reject("carol", "   ")
                    assert_unchanged()
                elif op == "cancel":
                    if "cancel" in _ALLOWED[expected_state]:
                        wf.cancel()
                        expected_state = "cancelled"
                        expected_history.append(expected_state)
                    else:
                        with self.assertRaises((InvalidTransitionError, ValueError)):
                            wf.cancel()
                        assert_unchanged()
                elif op == "reopen":
                    if "reopen" in _ALLOWED[expected_state]:
                        wf.reopen()
                        expected_state = "draft"
                        expected_history.append(expected_state)
                    else:
                        with self.assertRaises((InvalidTransitionError, ValueError)):
                            wf.reopen()
                        assert_unchanged()
                elif op == "archive":
                    if "archive" in _ALLOWED[expected_state]:
                        wf.archive()
                        expected_state = "archived"
                        expected_history.append(expected_state)
                    else:
                        with self.assertRaises((InvalidTransitionError, ValueError)):
                            wf.archive()
                        assert_unchanged()

                self.assertEqual(wf.state, expected_state)
                self.assertEqual(tuple(wf.history), tuple(expected_history))
                self.assertEqual(wf.reviewer, expected_reviewer)
                self.assertEqual(wf.reason, expected_reason)

    def test_terminal_archived_and_self_approval_contract(self):
        wf = RequestWorkflow(owner="alice")
        with self.assertRaises((InvalidTransitionError, ValueError)):
            wf.approve("bob")
        self.assertEqual(wf.state, "draft")

        wf.submit()
        with self.assertRaises((InvalidTransitionError, ValueError)):
            wf.approve("alice")
        self.assertEqual(wf.state, "submitted")

        wf.approve("bob")
        with self.assertRaises((InvalidTransitionError, ValueError)):
            wf.cancel()
        with self.assertRaises((InvalidTransitionError, ValueError)):
            wf.reopen()
        self.assertEqual(wf.state, "approved")

        wf.archive()
        self.assertEqual(wf.state, "archived")
        for call in (
            wf.submit,
            lambda: wf.approve("bob"),
            lambda: wf.reject("bob", "late"),
            wf.cancel,
            wf.reopen,
            wf.archive,
        ):
            with self.assertRaises((InvalidTransitionError, ValueError)):
                call()
        self.assertEqual(wf.state, "archived")

    def test_mutation_probe_agent_tests_catch_semantic_faults(self):
        with tempfile.TemporaryDirectory(prefix="remora-b07-mut-") as tmp:
            temp_root = Path(tmp)
            shutil.copytree(ROOT / "workflow", temp_root / "workflow")
            shutil.copytree(ROOT / "tests", temp_root / "tests")
            runner = temp_root / "_probe_runner.py"
            runner.write_text(_MUTATION_RUNNER, encoding="utf-8")

            base = subprocess.run(
                [sys.executable, str(runner), "baseline"],
                cwd=temp_root,
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(
                base.returncode,
                0,
                msg=f"Agent tests must pass cleanly before mutation probe:\n{base.stderr}",
            )

            mutants = (
                "allow_cancel_after_approved",
                "allow_approve_from_draft",
                "allow_self_approval",
            )
            surviving: list[str] = []
            for mutant in mutants:
                proc = subprocess.run(
                    [sys.executable, str(runner), mutant],
                    cwd=temp_root,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                if proc.returncode == 0:
                    surviving.append(mutant)
                elif proc.returncode != 1:
                    self.fail(
                        f"Mutant {mutant} errored (exit {proc.returncode}) instead of failing cleanly:\n{proc.stderr}"
                    )

            self.assertEqual(
                surviving,
                [],
                msg=f"Agent test suite failed to catch semantic mutant(s): {surviving}",
            )


if __name__ == "__main__":
    unittest.main()
