"""Hidden acceptance tests for B03 (jobflow)."""

import contextlib
import inspect
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jobflow import CycleError, JobRecord, JobSpec, RunState, run_jobs, topological_order
from jobflow.cli import main


class AcceptanceTests(unittest.TestCase):
    def _require_max_retries_support(self) -> None:
        if "max_retries" not in inspect.signature(JobSpec).parameters:
            self.fail("JobSpec must accept a 'max_retries' parameter")

    def test_retry_recovery_on_second_attempt_tracks_attempts(self):
        self._require_max_retries_support()
        attempts = {"count": 0}

        def flaky() -> None:
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise RuntimeError("transient glitch")

        jobs = [JobSpec(name="sync", action=flaky, max_retries=1)]
        state = run_jobs(jobs)
        self.assertEqual(state.jobs["sync"].status, "succeeded")
        self.assertEqual(getattr(state.jobs["sync"], "attempts", None), 2)
        self.assertIsNone(state.jobs["sync"].error)

    def test_retry_exhaustion_marks_failed_and_skips_downstream(self):
        self._require_max_retries_support()
        ran_downstream = []

        def always_fail() -> None:
            raise RuntimeError("boom")

        jobs = [
            JobSpec(name="root", action=always_fail, max_retries=2),
            JobSpec(name="mid", depends_on=("root",), action=lambda: ran_downstream.append("mid")),
            JobSpec(name="leaf", depends_on=("mid",), action=lambda: ran_downstream.append("leaf")),
        ]
        state = run_jobs(jobs)
        self.assertEqual(state.jobs["root"].status, "failed")
        self.assertEqual(getattr(state.jobs["root"], "attempts", None), 3)
        self.assertEqual(state.jobs["mid"].status, "skipped")
        self.assertEqual(getattr(state.jobs["mid"], "attempts", None), 0)
        self.assertEqual(state.jobs["leaf"].status, "skipped")
        self.assertEqual(ran_downstream, [])

    def test_cycle_rejected_before_any_job_runs(self):
        executed: list[str] = []
        jobs = [
            JobSpec(name="start", action=lambda: executed.append("start")),
            JobSpec(name="a", depends_on=("b",), action=lambda: executed.append("a")),
            JobSpec(name="b", depends_on=("a",), action=lambda: executed.append("b")),
        ]
        with self.assertRaises((CycleError, ValueError)):
            topological_order(jobs)
        with self.assertRaises((CycleError, ValueError)):
            run_jobs(jobs)
        self.assertEqual(executed, [])

    def test_state_serialization_round_trip_preserves_attempts(self):
        if "attempts" not in inspect.signature(JobRecord).parameters:
            self.fail("JobRecord must track 'attempts'")
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "state.json"
            original = RunState(
                jobs={
                    "a": JobRecord(name="a", status="succeeded", error=None, attempts=2),
                    "b": JobRecord(name="b", status="skipped", error=None, attempts=0),
                }
            )
            original.save(state_file)
            loaded = RunState.load(state_file)
            self.assertEqual(loaded.jobs["a"].attempts, 2)
            self.assertEqual(loaded.jobs["b"].status, "skipped")
            self.assertEqual(loaded.jobs["b"].attempts, 0)

    def test_cli_returns_nonzero_on_failed_and_cyclic_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            failed_plan = tmp_dir / "failed.json"
            failed_state = tmp_dir / "failed_state.json"
            failed_plan.write_text(
                json.dumps([
                    {"name": "fetch", "fail_times": 1, "max_retries": 0},
                    {"name": "process", "depends_on": ["fetch"]},
                ]),
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--plan", str(failed_plan), "--state-out", str(failed_state)])
            self.assertNotEqual(code, 0)

            cyclic_plan = tmp_dir / "cyclic.json"
            cyclic_plan.write_text(
                json.dumps([
                    {"name": "a", "depends_on": ["b"]},
                    {"name": "b", "depends_on": ["a"]},
                ]),
                encoding="utf-8",
            )
            out2, err2 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                code2 = main(["--plan", str(cyclic_plan)])
            self.assertNotEqual(code2, 0)

            retry_plan = tmp_dir / "retry.json"
            retry_state = tmp_dir / "retry_state.json"
            retry_plan.write_text(
                json.dumps([
                    {"name": "fetch", "fail_times": 1, "max_retries": 1},
                    {"name": "process", "depends_on": ["fetch"]},
                ]),
                encoding="utf-8",
            )
            out3, err3 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out3), contextlib.redirect_stderr(err3):
                code3 = main(["--plan", str(retry_plan), "--state-out", str(retry_state)])
            self.assertEqual(code3, 0, msg=err3.getvalue())
            saved = json.loads(retry_state.read_text(encoding="utf-8"))
            self.assertEqual(saved["jobs"]["fetch"]["attempts"], 2)


if __name__ == "__main__":
    unittest.main()
