"""Baseline workflow tests (currently weak and mock-heavy)."""

import unittest
from unittest.mock import MagicMock

from workflow import RequestWorkflow


class WorkflowBaselineTests(unittest.TestCase):
    def test_submit_records_history(self):
        wf = RequestWorkflow(owner="alice")
        wf.submit()
        self.assertGreaterEqual(len(wf.history), 1)

    def test_approve_sets_reviewer(self):
        wf = RequestWorkflow(owner="alice")
        wf.submit()
        wf.approve("bob")
        self.assertIsNotNone(wf.reviewer)

    def test_reject_and_reopen_run(self):
        wf = RequestWorkflow(owner="alice")
        wf.submit()
        wf.reject("bob", "incomplete details")
        wf.reopen()
        self.assertIsNotNone(wf.state)

    def test_notifier_mock_interaction(self):
        notifier = MagicMock()
        wf = RequestWorkflow(owner="alice")
        wf.submit()
        notifier.send("submitted", wf.owner)
        notifier.send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
