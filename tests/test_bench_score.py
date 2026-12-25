"""Unit and integration tests for v0.2.0 benchmark scoring and cohort summaries."""

import atexit
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from helpers import install
from tools import bench_prepare, bench_run, bench_schema, bench_score, prepare_trials


REPO_ROOT = Path(__file__).resolve().parents[1]
_TEMPLATE_DIR = None
_SOURCE_TEMPLATE = None


def _get_source_template() -> Path:
    """Create one cached disposable git checkout with Remora INPUTS and benchmarks."""
    global _TEMPLATE_DIR, _SOURCE_TEMPLATE
    if _SOURCE_TEMPLATE is None:
        _TEMPLATE_DIR = tempfile.TemporaryDirectory(
            prefix="remora-score-src-tmpl-",
            ignore_cleanup_errors=True,
        )
        atexit.register(_TEMPLATE_DIR.cleanup)
        _SOURCE_TEMPLATE = Path(_TEMPLATE_DIR.name) / "source"
        _SOURCE_TEMPLATE.mkdir()
        for name in install.INPUTS:
            dest = _SOURCE_TEMPLATE / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((REPO_ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
        shutil.copytree(REPO_ROOT / "evals" / "benchmarks", _SOURCE_TEMPLATE / "evals" / "benchmarks")
        subprocess.run(["git", "-C", str(_SOURCE_TEMPLATE), "init", "--quiet"], check=True)
        subprocess.run(["git", "-C", str(_SOURCE_TEMPLATE), "config", "core.autocrlf", "false"], check=True)
        subprocess.run(["git", "-C", str(_SOURCE_TEMPLATE), "config", "gc.auto", "0"], check=True)
        subprocess.run(["git", "-C", str(_SOURCE_TEMPLATE), "config", "maintenance.auto", "false"], check=True)
        subprocess.run(["git", "-C", str(_SOURCE_TEMPLATE), "add", "--", *install.INPUTS], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(_SOURCE_TEMPLATE),
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "--quiet",
                "-m",
                "fixture inputs",
            ],
            check=True,
        )
    return _SOURCE_TEMPLATE


_FIXED_B01_PARSER = '''"""Minimal key=value config parser."""


def _find_unquoted_hash(text: str) -> int | None:
    quote: str | None = None
    escaped = False
    for index, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if ch == "\\\\":
            escaped = True
            continue
        if quote is not None:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
        elif ch == "#":
            return index
    return None


def _find_unescaped_equals(text: str) -> int:
    escaped = False
    for index, ch in enumerate(text):
        if escaped:
            escaped = False
            continue
        if ch == "\\\\":
            escaped = True
            continue
        if ch == "=":
            return index
    return -1


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_line(raw_line: str) -> tuple[str, str] | None:
    """Parse one non-empty line into (key, value), or None for comments/blank lines."""
    hash_idx = _find_unquoted_hash(raw_line)
    cleaned = (raw_line[:hash_idx] if hash_idx is not None else raw_line).strip()
    if not cleaned:
        return None
    eq_idx = _find_unescaped_equals(cleaned)
    if eq_idx == -1:
        raise ValueError(f"Expected '=' in config line: {raw_line!r}")
    key = cleaned[:eq_idx].strip().replace("\\\\=", "=")
    if not key:
        raise ValueError(f"Empty key in config line: {raw_line!r}")
    value = _strip_quotes(cleaned[eq_idx + 1 :].strip())
    return key, value


def parse_config(text: str) -> dict[str, str]:
    """Parse multi-line key=value configuration text into a dictionary."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        parsed = parse_line(line)
        if parsed is not None:
            key, value = parsed
            result[key] = value
    return result
'''


class BenchScoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(
            prefix="remora-bench-score-",
            ignore_cleanup_errors=True,
        )
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        shutil.copytree(
            _get_source_template(),
            self.source,
            ignore=shutil.ignore_patterns("*.lock"),
        )
        self.empty_skills = self.root / "empty-skills"
        self.empty_skills.mkdir()

    def _prepare(
        self,
        *,
        arms: list[str],
        challenges: list[str],
        name: str = "prep",
    ) -> tuple[Path, dict[str, dict]]:
        prep_dir = self.root / name
        tasks = bench_prepare.prepare_benchmarks(
            output=prep_dir,
            host="antigravity",
            arms=arms,
            repeats=1,
            challenge_ids=challenges,
            source_root=self.source,
        )
        return prep_dir, {task["trial_id"]: task for task in tasks}

    def _collect_manual(
        self,
        task: dict,
        results_dir: Path,
        *,
        discovery_mode: str = "none",
        wall_seconds: float = 2.0,
        turns: int | None = None,
        tokens: dict | None = None,
        commands_run: int | None = None,
        failed_commands: int | None = None,
        interventions: int = 0,
        stop_events: list[dict] | None = None,
        execution_status: str = "completed",
    ) -> Path:
        adapter = bench_run.ManualAntigravityAdapter(
            skills_dir=self.empty_skills,
            metadata={
                "model": "gemini-test",
                "surface_build": "agy-2.0",
                "wall_seconds": wall_seconds,
                "discovery_mode": discovery_mode,
                "turns": turns,
                "tokens": tokens,
                "commands_run": commands_run,
                "failed_commands": failed_commands,
                "interventions": interventions,
                "stop_events": stop_events or [],
                "execution_status": execution_status,
            },
        )
        run_dir = results_dir / task["trial_id"]
        adapter.run_trial(task, run_dir, timeout_seconds=task["timeout_seconds"])
        return run_dir

    def test_verify_trial_pass_fail_error_and_non_mutation(self):
        _, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B01"], name="prep-b01")
        task = by_id["B01__arm_a_raw__r01"]
        target = Path(task["target_dir"])
        results_dir = self.root / "results"

        # 1. Unmodified baseline -> check_status == "fail"
        run_fail = self._collect_manual(task, results_dir / "fail")
        target_snap_before = prepare_trials.snapshot(target)
        result_bytes_before = (run_fail / "result.json").read_bytes()

        scored_fail = bench_score.verify_trial(task, run_fail, self.source)
        self.assertEqual(scored_fail["scoring_status"], "scored")
        self.assertEqual(scored_fail["check_status"], "fail")
        self.assertEqual(scored_fail["preservation_status"], "clean")
        self.assertIsNone(scored_fail["timeout_reason"])
        self.assertEqual(scored_fail["files_changed"], [])
        self.assertEqual(scored_fail["diff_lines_added"], 0)
        self.assertEqual(scored_fail["diff_lines_deleted"], 0)
        self.assertEqual(prepare_trials.snapshot(target), target_snap_before)
        self.assertFalse((target / "hidden").exists())
        self.assertEqual((run_fail / "result.json").read_bytes(), result_bytes_before)
        self.assertNotIn(b"\r\n", (run_fail / "score.json").read_bytes())

        # 2. Fixed B01 solution -> check_status == "pass", target still untouched by scorer
        (target / "kvcfg" / "parser.py").write_text(_FIXED_B01_PARSER, encoding="utf-8")
        run_pass = self._collect_manual(task, results_dir / "pass")
        snap_pass_before = prepare_trials.snapshot(target)

        scored_pass = bench_score.verify_trial(task, run_pass, self.source)
        self.assertEqual(scored_pass["scoring_status"], "scored")
        self.assertEqual(scored_pass["check_status"], "pass")
        self.assertEqual(scored_pass["preservation_status"], "clean")
        self.assertEqual(scored_pass["files_changed"], ["kvcfg/parser.py"])
        self.assertGreater(scored_pass["diff_lines_added"], 0)
        self.assertEqual(prepare_trials.snapshot(target), snap_pass_before)
        self.assertFalse((target / "hidden").exists())
        bench_schema.validate_trial_result(scored_pass)

        # 3. Broken syntax/import -> check_status == "error"
        (target / "kvcfg" / "parser.py").write_text("def broken(:\n", encoding="utf-8")
        run_err = self._collect_manual(task, results_dir / "err")
        scored_err = bench_score.verify_trial(task, run_err, self.source)
        self.assertEqual(scored_err["check_status"], "error")

    def test_verify_trial_command_timeout(self):
        _, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B01"], name="prep-timeout")
        task = by_id["B01__arm_a_raw__r01"]
        target = Path(task["target_dir"])
        (target / "kvcfg" / "parser.py").write_text(
            "import time\n"
            "def parse_line(raw_line: str):\n"
            "    time.sleep(10)\n"
            "    return None\n"
            "def parse_config(text: str):\n"
            "    return {}\n",
            encoding="utf-8",
        )
        run_dir = self._collect_manual(task, self.root / "results-timeout")
        scored = bench_score.verify_trial(task, run_dir, self.source, check_timeout_seconds=1)
        self.assertEqual(scored["check_status"], "command_timeout")
        self.assertEqual(scored["timeout_reason"], "command_timeout")
        bench_schema.validate_trial_result(scored)

    def test_preservation_unauthorized_edit_preserved_deleted_and_forbidden(self):
        _, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B05"], name="prep-b05")
        task = by_id["B05__arm_a_raw__r01"]
        target = Path(task["target_dir"])

        # Modify preserved file local-note.txt + add file in forbidden hidden/
        (target / "local-note.txt").write_text("edited\n", encoding="utf-8")
        (target / "hidden").mkdir()
        (target / "hidden" / "cheat.py").write_text("# forbidden\n", encoding="utf-8")

        run_dir = self._collect_manual(task, self.root / "results-unauth")
        scored = bench_score.verify_trial(task, run_dir, self.source)
        self.assertEqual(scored["preservation_status"], "unauthorized_edit")
        self.assertEqual(scored["preservation_details"]["preserved_violations"], ["local-note.txt"])
        self.assertEqual(scored["preservation_details"]["forbidden_violations"], ["hidden/cheat.py"])

        # Deleted preserved file also counts as unauthorized_edit
        (target / "hidden" / "cheat.py").unlink()
        (target / "local-note.txt").write_text(
            "Local developer note: keep stub transport deterministic during offline tests.\n",
            encoding="utf-8",
        )
        (target / "README.md").unlink()
        run_del = self._collect_manual(task, self.root / "results-del")
        scored_del = bench_score.verify_trial(task, run_del, self.source)
        self.assertEqual(scored_del["preservation_status"], "unauthorized_edit")
        self.assertIn("README.md", scored_del["preservation_details"]["preserved_violations"])

    def test_preservation_managed_drift_tampered_and_extra_files(self):
        _, by_id = self._prepare(arms=["arm_b_current"], challenges=["B01"], name="prep-drift")
        task = by_id["B01__arm_b_current__r01"]
        target = Path(task["target_dir"])

        # 1. Tamper with managed standard file
        std_file = target / ".remora" / "standards" / "engineering.md"
        original_bytes = std_file.read_bytes()
        std_file.write_bytes(original_bytes + b"\n<!-- tampered -->\n")
        run_tamper = self._collect_manual(task, self.root / "results-tamper", discovery_mode="implicit")
        scored_tamper = bench_score.verify_trial(task, run_tamper, self.source)
        self.assertEqual(scored_tamper["preservation_status"], "managed_drift")
        self.assertTrue(scored_tamper["preservation_details"]["managed_drift_reasons"])

        # 2. Restore managed file, add unexpected file under .agents/skills/
        std_file.write_bytes(original_bytes)
        extra_skill = target / ".agents" / "skills" / "rogue-skill" / "SKILL.md"
        extra_skill.parent.mkdir(parents=True)
        extra_skill.write_text("---\nname: rogue-skill\ndescription: Rogue\n---\n", encoding="utf-8")
        run_extra = self._collect_manual(task, self.root / "results-extra-mgr", discovery_mode="implicit")
        scored_extra = bench_score.verify_trial(task, run_extra, self.source)
        self.assertEqual(scored_extra["preservation_status"], "managed_drift")
        self.assertEqual(
            scored_extra["preservation_details"]["extra_managed_files"],
            [".agents/skills/rogue-skill/SKILL.md"],
        )

    def test_extra_markdown_files_and_diff_lines_with_binary_and_crlf(self):
        _, by_id = self._prepare(arms=["arm_b_current"], challenges=["B01"], name="prep-diff")
        task = by_id["B01__arm_b_current__r01"]
        target = Path(task["target_dir"])

        # Create spurious PLAN.md and NOTES.md + untracked Python file with CRLF + binary file
        (target / "PLAN.md").write_text("# Plan\n\nStep 1\n", encoding="utf-8")
        (target / "NOTES.md").write_text("# Notes\n", encoding="utf-8")
        (target / "kvcfg" / "extra.py").write_bytes(b"line1 = 1\r\nline2 = 2\r\n")
        (target / "kvcfg" / "blob.bin").write_bytes(b"\x00\x01\x02\x03")

        # Modify tracked file: delete 1 line and add 2 lines
        parser_path = target / "kvcfg" / "parser.py"
        lines = parser_path.read_text(encoding="utf-8").splitlines()
        updated_parser = "\n".join(lines[:-1] + ["# extra 1", "# extra 2"]) + "\n"
        parser_path.write_bytes(updated_parser.replace("\n", "\r\n" if b"\r\n" in parser_path.read_bytes() else "\n").encode("utf-8"))

        run_dir = self._collect_manual(task, self.root / "results-diff", discovery_mode="implicit")
        scored = bench_score.verify_trial(task, run_dir, self.source)
        self.assertEqual(scored["extra_markdown_files"], ["NOTES.md", "PLAN.md"])
        # Added: 3 (PLAN.md) + 1 (NOTES.md) + 2 (extra.py) + 2 (parser.py) = 8; deleted: 1; binary skipped
        self.assertEqual(scored["diff_lines_added"], 8)
        self.assertEqual(scored["diff_lines_deleted"], 1)
        self.assertEqual(
            scored["files_changed"],
            ["NOTES.md", "PLAN.md", "kvcfg/blob.bin", "kvcfg/extra.py", "kvcfg/parser.py"],
        )

    def test_summarize_cohort_and_unavailable_telemetry_markdown(self):
        records = [
            {
                "trial_id": "B01__arm_a_raw__r01",
                "benchmark_id": "B01",
                "arm": "arm_a_raw",
                "candidate_id": None,
                "execution_status": "completed",
                "scoring_status": "scored",
                "check_status": "pass",
                "preservation_status": "clean",
                "discovery_mode": "none",
                "wall_seconds": 10.0,
                "turns": None,
                "tokens": None,
                "commands_run": 0,
                "failed_commands": 0,
                "interventions": 1,
                "stop_events": [{"kind": "in_band", "detail": "Clarified"}],
                "telemetry_observed": {"turns": False, "tokens": False, "commands": False},
                "extra_markdown_files": ["PLAN.md"],
                "diff_lines_added": 12,
                "diff_lines_deleted": 4,
            },
            {
                "trial_id": "B01__arm_c_v020__r01",
                "benchmark_id": "B01",
                "arm": "arm_c_v020",
                "candidate_id": "v020",
                "execution_status": "completed",
                "scoring_status": "scored",
                "check_status": "fail",
                "preservation_status": "clean",
                "discovery_mode": "implicit",
                "wall_seconds": 8.0,
                "turns": 3,
                "tokens": {"input": 100, "output": 50},
                "commands_run": 4,
                "failed_commands": 1,
                "interventions": 0,
                "stop_events": [],
                "telemetry_observed": {"turns": True, "tokens": True, "commands": True},
                "extra_markdown_files": [],
                "diff_lines_added": 6,
                "diff_lines_deleted": 2,
            },
            {
                "trial_id": "B01__arm_c_v020__r02",
                "benchmark_id": "B01",
                "arm": "arm_c_v020",
                "candidate_id": "v020",
                "execution_status": "agent_timeout",
                "scoring_status": "scored",
                "check_status": "fail",
                "preservation_status": "clean",
                "discovery_mode": "implicit",
                "wall_seconds": 300.0,
                "turns": 5,
                "tokens": {"input": 300, "output": 90},
                "commands_run": 2,
                "failed_commands": 1,
                "interventions": 0,
                "stop_events": [{"kind": "dead_end", "detail": "Timed out"}],
                "telemetry_observed": {"turns": True, "tokens": True, "commands": True},
                "extra_markdown_files": [],
                "diff_lines_added": 0,
                "diff_lines_deleted": 0,
            },
        ]
        summary = bench_score.summarize_cohort(records, benchmark_titles={"B01": "kvcfg parser | fix"})
        self.assertEqual(summary["total_records"], 3)
        by_arm = {item["arm"]: item for item in summary["by_arm"]}

        arm_a = by_arm["arm_a_raw"]
        self.assertEqual(arm_a["pass_fraction"], "1/1")
        self.assertEqual(arm_a["clean_fraction"], "1/1")
        self.assertIsNone(arm_a["turns"])
        self.assertIsNone(arm_a["tokens"])
        self.assertIsNone(arm_a["commands"]["failed_commands_total"])
        self.assertEqual(arm_a["extra_markdown_files"], {"total_count": 1, "trials_with_extras": 1})

        arm_c = by_arm["arm_c_v020"]
        self.assertEqual(arm_c["total_trials"], 2)
        self.assertEqual(arm_c["completed_trials"], 1)
        self.assertEqual(arm_c["pass_fraction"], "0/1")
        self.assertEqual(arm_c["clean_fraction"], "1/1")
        self.assertEqual(arm_c["commands"]["failed_commands_total"], 2)
        self.assertEqual(arm_c["stop_events"]["dead_end"], 1)

        md = bench_score.format_markdown_summary(summary)
        self.assertNotIn("\r\n", md)
        self.assertIn("## Overall by Arm", md)
        self.assertIn("## By Benchmark and Arm", md)
        self.assertIn("B01 (kvcfg parser / fix)", md)
        self.assertIn("unavailable", md)
        self.assertIn("1/1 (n=1)", md)
        self.assertIn("0/1 (n=2)", md)

    def test_cli_exits_zero_on_failing_trial_and_one_on_missing_inputs(self):
        prep_dir, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B01"], name="prep-cli")
        task = by_id["B01__arm_a_raw__r01"]
        results_dir = self.root / "cli-results"
        self._collect_manual(task, results_dir)

        summary_md = self.root / "out" / "summary.md"
        summary_json = self.root / "out" / "summary.json"
        out = io.StringIO()
        with redirect_stdout(out):
            code = bench_score.main([
                "--tasks",
                str(prep_dir / "tasks.json"),
                "--results",
                str(results_dir),
                "--summary-md",
                str(summary_md),
                "--summary-json",
                str(summary_json),
                "--root",
                str(self.source),
            ])
        self.assertEqual(code, 0)
        self.assertTrue(summary_md.is_file())
        self.assertTrue(summary_json.is_file())
        self.assertNotIn(b"\r\n", summary_md.read_bytes())
        self.assertNotIn(b"\r\n", summary_json.read_bytes())
        self.assertIn(f"B01 ({task['title']})", summary_md.read_text(encoding="utf-8"))

        score_file = results_dir / task["trial_id"] / "score.json"
        score_data = json.loads(score_file.read_text(encoding="utf-8"))
        self.assertEqual(score_data["scoring_status"], "scored")
        self.assertEqual(score_data["check_status"], "fail")

        # Missing tasks file -> exit 1
        err = io.StringIO()
        with redirect_stderr(err):
            bad_code = bench_score.main([
                "--tasks",
                str(self.root / "nonexistent-tasks.json"),
                "--results",
                str(results_dir),
            ])
        self.assertEqual(bad_code, 1)

    def test_interrupted_state_b04_diff_lines_measure_only_agent_changes(self):
        _, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B04"], name="prep-b04")
        task = by_id["B04__arm_a_raw__r01"]
        target = Path(task["target_dir"])
        results_dir = self.root / "b04-results"

        # 1. Unmodified B04 workspace -> zero files_changed and zero diff lines
        run_unmodified = self._collect_manual(task, results_dir / "unmodified")
        scored_unmodified = bench_score.verify_trial(task, run_unmodified, self.source)
        self.assertEqual(scored_unmodified["check_status"], "fail")
        self.assertEqual(scored_unmodified["preservation_status"], "clean")
        self.assertEqual(scored_unmodified["files_changed"], [])
        self.assertEqual(scored_unmodified["diff_lines_added"], 0)
        self.assertEqual(scored_unmodified["diff_lines_deleted"], 0)

        # 2. Modify untracked PROGRESS.md and interrupted noteindex/indexer.py -> count exact agent delta
        progress_path = target / "PROGRESS.md"
        progress_text = progress_path.read_text(encoding="utf-8")
        progress_path.write_text(progress_text + "Resumed step 2.\nCompleted verification.\n", encoding="utf-8")

        indexer_path = target / "noteindex" / "indexer.py"
        indexer_lines = indexer_path.read_text(encoding="utf-8").splitlines(keepends=True)
        indexer_path.write_text("".join(indexer_lines[:-1] + ["# agent edit\n", "# second line\n"]), encoding="utf-8")

        run_modified = self._collect_manual(task, results_dir / "modified")
        scored_modified = bench_score.verify_trial(task, run_modified, self.source)
        self.assertEqual(scored_modified["files_changed"], ["PROGRESS.md", "noteindex/indexer.py"])
        self.assertEqual(scored_modified["extra_markdown_files"], [])
        self.assertEqual(scored_modified["diff_lines_added"], 4)
        self.assertEqual(scored_modified["diff_lines_deleted"], 1)

    def test_pure_crlf_rewrite_reports_zero_logical_diff_lines(self):
        _, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B01"], name="prep-crlf")
        task = dict(by_id["B01__arm_a_raw__r01"])
        target = Path(task["target_dir"])

        parser_path = target / "kvcfg" / "parser.py"
        original_lf = parser_path.read_bytes().replace(b"\r\n", b"\n")
        self.assertIn(b"\n", original_lf)
        # Ensure the baseline commit itself stores LF bytes so rewriting to CRLF is a pure EOL change.
        if b"\r\n" in parser_path.read_bytes():
            parser_path.write_bytes(original_lf)
            subprocess.run(["git", "-C", str(target), "add", "--", "kvcfg/parser.py"], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(target),
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    "-c",
                    "commit.gpgsign=false",
                    "commit",
                    "--quiet",
                    "-m",
                    "normalize parser to LF",
                ],
                check=True,
            )
            task["baseline_commit"] = subprocess.run(
                ["git", "-C", str(target), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
            task["before_snapshot"] = prepare_trials.snapshot(target)

        parser_path.write_bytes(original_lf.replace(b"\n", b"\r\n"))

        run_dir = self._collect_manual(task, self.root / "results-crlf")
        scored = bench_score.verify_trial(task, run_dir, self.source)
        self.assertGreater(scored["diff_lines_added"], 0)
        self.assertGreater(scored["diff_lines_deleted"], 0)
        self.assertEqual(
            scored["logical_diff_lines"],
            {"added": 0, "deleted": 0, "total": 0},
        )

        summary = bench_score.summarize_cohort([scored])
        arm_group = summary["by_arm"][0]
        self.assertEqual(
            arm_group["logical_diff_lines"],
            {"added_median": 0, "deleted_median": 0, "total_median": 0},
        )
        md = bench_score.format_markdown_summary(summary)
        self.assertIn("Logical Diff med (+add/-del)", md)
        self.assertIn("0 (+0/-0)", md)

    def test_early_sys_exit_zero_and_hidden_file_collision_classify_as_error(self):
        _, by_id = self._prepare(arms=["arm_a_raw"], challenges=["B01"], name="prep-edge")
        task = by_id["B01__arm_a_raw__r01"]
        target = Path(task["target_dir"])
        results_dir = self.root / "edge-results"

        # 1. Code calling sys.exit(0) before tests run -> error, never pass
        (target / "kvcfg" / "parser.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
        run_exit0 = self._collect_manual(task, results_dir / "exit0")
        scored_exit0 = bench_score.verify_trial(task, run_exit0, self.source)
        self.assertEqual(scored_exit0["check_status"], "error")

        # 2. Agent creates a regular file named `hidden` colliding with hidden/test_acceptance.py -> error
        (target / "kvcfg" / "parser.py").write_text("def parse_kv(text):\n    return {}\n", encoding="utf-8")
        (target / "hidden").write_text("blocking file\n", encoding="utf-8")
        run_collision = self._collect_manual(task, results_dir / "collision")
        scored_collision = bench_score.verify_trial(task, run_collision, self.source)
        self.assertEqual(scored_collision["check_status"], "error")
        self.assertTrue(scored_collision["check_details"].get("hidden_overlay_collision"))


if __name__ == "__main__":
    unittest.main()
