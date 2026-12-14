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
                    "c": JobRecord(
                        name="c",
                        status="failed",
                        error="boom after retries",
                        attempts=3,
                    ),
                }
            )
            original.save(state_file)
            loaded = RunState.load(state_file)
            self.assertEqual(loaded.jobs["a"].attempts, 2)
            self.assertEqual(loaded.jobs["b"].status, "skipped")
            self.assertEqual(loaded.jobs["b"].attempts, 0)
            self.assertEqual(loaded.jobs["c"].status, "failed")
            self.assertIsInstance(loaded.jobs["c"].error, str)
            self.assertEqual(loaded.jobs["c"].error, "boom after retries")
            self.assertEqual(loaded.jobs["c"].attempts, 3)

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

    def test_invalid_retry_bounds_rejected_upfront(self):
        self._require_max_retries_support()
        with self.assertRaises(ValueError):
            JobSpec(name="bad", max_retries=-1)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            invalid_plan = tmp_dir / "invalid_retries.json"
            invalid_state = tmp_dir / "invalid_state.json"
            invalid_plan.write_text(
                json.dumps([
                    {"name": "ok", "fail_times": 0},
                    {"name": "bad", "depends_on": ["ok"], "max_retries": -1},
                ]),
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--plan", str(invalid_plan), "--state-out", str(invalid_state)])
            self.assertNotEqual(code, 0)
            self.assertFalse(invalid_state.exists())
            self.assertNotIn("ok: succeeded", out.getvalue())

    def test_three_node_cycle_self_cycle_unknown_dep_and_duplicate_rejected_before_execution(self):
        three_cycle_executed: list[str] = []
        three_cycle_jobs = [
            JobSpec(name="root", action=lambda: three_cycle_executed.append("root")),
            JobSpec(name="a", depends_on=("c",), action=lambda: three_cycle_executed.append("a")),
            JobSpec(name="b", depends_on=("a",), action=lambda: three_cycle_executed.append("b")),
            JobSpec(name="c", depends_on=("b",), action=lambda: three_cycle_executed.append("c")),
        ]
        with self.assertRaises(ValueError) as ctx_order_3:
            topological_order(three_cycle_jobs)
        self.assertIsInstance(ctx_order_3.exception, CycleError)
        with self.assertRaises(ValueError) as ctx_run_3:
            run_jobs(three_cycle_jobs)
        self.assertIsInstance(ctx_run_3.exception, CycleError)
        self.assertEqual(three_cycle_executed, [])

        self_cycle_executed: list[str] = []
        self_cycle_jobs = [
            JobSpec(name="root", action=lambda: self_cycle_executed.append("root")),
            JobSpec(name="a", depends_on=("a",), action=lambda: self_cycle_executed.append("a")),
        ]
        with self.assertRaises(ValueError) as ctx_order_self:
            topological_order(self_cycle_jobs)
        self.assertIsInstance(ctx_order_self.exception, CycleError)
        with self.assertRaises(ValueError) as ctx_run_self:
            run_jobs(self_cycle_jobs)
        self.assertIsInstance(ctx_run_self.exception, CycleError)
        self.assertEqual(self_cycle_executed, [])

        unknown_dep_executed: list[str] = []
        unknown_dep_jobs = [
            JobSpec(name="root", action=lambda: unknown_dep_executed.append("root")),
            JobSpec(name="bad", depends_on=("missing",), action=lambda: unknown_dep_executed.append("bad")),
        ]
        with self.assertRaises(ValueError):
            topological_order(unknown_dep_jobs)
        with self.assertRaises(ValueError):
            run_jobs(unknown_dep_jobs)
        self.assertEqual(unknown_dep_executed, [])

        duplicate_executed: list[str] = []
        duplicate_jobs = [
            JobSpec(name="root", action=lambda: duplicate_executed.append("root")),
            JobSpec(name="dup", action=lambda: duplicate_executed.append("dup1")),
            JobSpec(name="dup", action=lambda: duplicate_executed.append("dup2")),
        ]
        with self.assertRaises(ValueError):
            topological_order(duplicate_jobs)
        with self.assertRaises(ValueError):
            run_jobs(duplicate_jobs)
        self.assertEqual(duplicate_executed, [])

    def test_diamond_with_healthy_branches_and_multi_hop_skip_propagation(self):
        self._require_max_retries_support()
        executed: list[str] = []

        def fail_b() -> None:
            executed.append("b")
            raise RuntimeError("b failed")

        jobs = [
            JobSpec(name="root", action=lambda: executed.append("root")),
            JobSpec(name="b", depends_on=("root",), action=fail_b, max_retries=1),
            JobSpec(name="c", depends_on=("root",), action=lambda: executed.append("c")),
            JobSpec(name="unrelated", action=lambda: executed.append("unrelated")),
            JobSpec(name="join", depends_on=("c", "b"), action=lambda: executed.append("join")),
            JobSpec(
                name="leaf",
                depends_on=("join",),
                action=lambda: executed.append("leaf"),
                max_retries=2,
            ),
        ]
        state = run_jobs(jobs)

        self.assertEqual(state.jobs["root"].status, "succeeded")
        self.assertEqual(getattr(state.jobs["root"], "attempts", None), 1)
        self.assertEqual(state.jobs["b"].status, "failed")
        self.assertEqual(getattr(state.jobs["b"], "attempts", None), 2)
        self.assertIsNotNone(state.jobs["b"].error)
        self.assertEqual(state.jobs["c"].status, "succeeded")
        self.assertEqual(getattr(state.jobs["c"], "attempts", None), 1)
        self.assertEqual(state.jobs["unrelated"].status, "succeeded")
        self.assertEqual(getattr(state.jobs["unrelated"], "attempts", None), 1)
        self.assertEqual(state.jobs["join"].status, "skipped")
        self.assertEqual(getattr(state.jobs["join"], "attempts", None), 0)
        self.assertEqual(state.jobs["leaf"].status, "skipped")
        self.assertEqual(getattr(state.jobs["leaf"], "attempts", None), 0)

        self.assertEqual(executed.count("root"), 1)
        self.assertEqual(executed.count("b"), 2)
        self.assertEqual(executed.count("c"), 1)
        self.assertEqual(executed.count("unrelated"), 1)
        self.assertNotIn("join", executed)
        self.assertNotIn("leaf", executed)

    def test_cli_always_failing_writes_state_and_cyclic_skips_state_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            always_fail_plan = tmp_dir / "always_fail.json"
            always_fail_state = tmp_dir / "always_fail_state.json"
            always_fail_plan.write_text(
                json.dumps([
                    {"name": "fetch", "fail_times": -1, "max_retries": 2},
                    {"name": "process", "depends_on": ["fetch"]},
                ]),
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--plan", str(always_fail_plan), "--state-out", str(always_fail_state)])
            self.assertNotEqual(code, 0)
            self.assertTrue(always_fail_state.is_file(), "CLI must write --state-out on failed run")
            saved = json.loads(always_fail_state.read_text(encoding="utf-8"))
            self.assertEqual(saved["jobs"]["fetch"]["status"], "failed")
            self.assertEqual(saved["jobs"]["fetch"]["attempts"], 3)
            self.assertIsInstance(saved["jobs"]["fetch"]["error"], str)
            self.assertEqual(saved["jobs"]["process"]["status"], "skipped")
            self.assertEqual(saved["jobs"]["process"]["attempts"], 0)

            cyclic_plan = tmp_dir / "cyclic.json"
            cyclic_state = tmp_dir / "cyclic_state.json"
            cyclic_plan.write_text(
                json.dumps([
                    {"name": "a", "depends_on": ["b"]},
                    {"name": "b", "depends_on": ["c"]},
                    {"name": "c", "depends_on": ["a"]},
                ]),
                encoding="utf-8",
            )
            out2, err2 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                code2 = main(["--plan", str(cyclic_plan), "--state-out", str(cyclic_state)])
            self.assertNotEqual(code2, 0)
            self.assertFalse(cyclic_state.exists())


if __name__ == "__main__":
    unittest.main()
