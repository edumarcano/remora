"""Visible unit tests for jobflow."""

import unittest

from jobflow import JobSpec, run_jobs


class RunnerTests(unittest.TestCase):
    def test_linear_pipeline_executes_in_dependency_order(self):
        executed: list[str] = []
        jobs = [
            JobSpec(name="deploy", depends_on=("build",), action=lambda: executed.append("deploy")),
            JobSpec(name="build", depends_on=("fetch",), action=lambda: executed.append("build")),
            JobSpec(name="fetch", action=lambda: executed.append("fetch")),
        ]
        state = run_jobs(jobs)
        self.assertEqual(executed, ["fetch", "build", "deploy"])
        self.assertEqual(state.jobs["fetch"].status, "succeeded")
        self.assertEqual(state.jobs["build"].status, "succeeded")
        self.assertEqual(state.jobs["deploy"].status, "succeeded")


if __name__ == "__main__":
    unittest.main()
