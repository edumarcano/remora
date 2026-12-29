"""Tests for v0.2.0 benchmark preparation, parking, and runner adapters."""

import atexit
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from helpers import install
from tools import bench_prepare, bench_run, bench_schema


REPO_ROOT = Path(__file__).resolve().parents[1]
_TEMPLATE_DIR = None
_SOURCE_TEMPLATE = None


def _get_source_template() -> Path:
    """Create one cached disposable git checkout with Remora INPUTS and benchmarks."""
    global _TEMPLATE_DIR, _SOURCE_TEMPLATE
    if _SOURCE_TEMPLATE is None:
        _TEMPLATE_DIR = tempfile.TemporaryDirectory(
            prefix="remora-bench-src-tmpl-",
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


class _FakePopen:
    """Minimal Popen double writing controlled stdout/stderr streams."""

    def __init__(self, stdout_handle, stderr_handle, stdout_text="", stderr_text="", returncode=0, timeout=False):
        self.pid = 424242
        self.returncode = returncode
        self._stdout_handle = stdout_handle
        self._stderr_handle = stderr_handle
        self._stdout_text = stdout_text
        self._stderr_text = stderr_text
        self._timeout = timeout
        self.stdin_data = None
        self.killed = False
        self.waited = False

    def communicate(self, input=None, timeout=None):  # noqa: A002
        del timeout
        self.stdin_data = input
        self._stdout_handle.write(self._stdout_text)
        self._stdout_handle.flush()
        self._stderr_handle.write(self._stderr_text)
        self._stderr_handle.flush()
        if self._timeout:
            raise subprocess.TimeoutExpired(cmd=["codex"], timeout=1)
        return ("", "")

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self):
        self.waited = True
        return self.returncode


class BenchPrepareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(
            prefix="remora-bench-prep-",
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

    def test_prepare_arm_a_raw_and_arm_b_current_and_arm_c_candidate(self):
        candidate_dir = self.root / "candidates" / "v020"
        skill_rel = "skills/remora-plan-change/SKILL.md"
        original_skill = (self.source / skill_rel).read_text(encoding="utf-8")
        modified_skill = original_skill + "\n<!-- candidate v020 marker -->\n"
        (candidate_dir / skill_rel).parent.mkdir(parents=True, exist_ok=True)
        (candidate_dir / skill_rel).write_bytes(modified_skill.encode("utf-8"))

        output = self.root / "run-out"
        tasks = bench_prepare.prepare_benchmarks(
            output=output,
            host="antigravity",
            arms=["arm_a_raw", "arm_b_current", "arm_c_v020"],
            candidates=[candidate_dir],
            repeats=1,
            challenge_ids=["B01"],
            source_root=self.source,
        )
        self.assertEqual(len(tasks), 3)
        by_arm = {task["arm"]: task for task in tasks}

        # Arm A: zero .remora/.agents, AGENTS.md byte-identical to workspace baseline, no hidden/
        arm_a_target = Path(by_arm["arm_a_raw"]["target_dir"])
        self.assertFalse((arm_a_target / ".remora").exists())
        self.assertFalse((arm_a_target / ".agents").exists())
        self.assertFalse((arm_a_target / "hidden").exists())
        self.assertEqual(
            (arm_a_target / "AGENTS.md").read_bytes(),
            (self.source / "evals/benchmarks/B01/workspace/AGENTS.md").read_bytes(),
        )

        # Arm B: Remora installed and valid + AGENTS.md routing appended once
        arm_b_target = Path(by_arm["arm_b_current"]["target_dir"])
        install.validate(arm_b_target, by_arm["arm_b_current"]["expected_manifest"])
        self.assertIn(bench_prepare.ROUTING_LINE, (arm_b_target / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertFalse((arm_b_target / "hidden").exists())

        # Arm C: candidate overlay applied without altering source checkout
        arm_c_target = Path(by_arm["arm_c_v020"]["target_dir"])
        install.validate(arm_c_target, by_arm["arm_c_v020"]["expected_manifest"])
        installed_skill = (arm_c_target / ".agents/skills/remora-plan-change/SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("<!-- candidate v020 marker -->", installed_skill)
        self.assertNotIn(
            "<!-- candidate v020 marker -->",
            (self.source / skill_rel).read_text(encoding="utf-8"),
        )

        # Generated artifacts use LF line endings
        self.assertNotIn(b"\r\n", (output / "tasks.json").read_bytes())
        self.assertNotIn(b"\r\n", (output / "antigravity-tasks.md").read_bytes())
        runbook = (output / "antigravity-tasks.md").read_text(encoding="utf-8")
        self.assertIn("B01__arm_a_raw__r01", runbook)
        self.assertIn("collect-manual", runbook)

    def test_apply_remora_routing_is_idempotent_and_preserves_existing_content(self):
        agents = self.root / "AGENTS.md"
        agents.write_bytes(b"# Project Rules\n\nKeep tests green.\n")
        bench_prepare.apply_remora_routing(agents)
        first = agents.read_bytes()
        self.assertNotIn(b"\r\n", first)
        self.assertIn(b"# Project Rules\n\nKeep tests green.\n\n## Remora workflow", first)

        bench_prepare.apply_remora_routing(agents)
        self.assertEqual(agents.read_bytes(), first)

    def test_materialize_candidate_source_rejects_bad_inputs(self):
        # Non-INPUTS file rejected
        bad_file_cand = self.root / "cand_non_input"
        bad_file_cand.mkdir()
        (bad_file_cand / "README.md").write_text("not allowed\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not a valid Remora source input"):
            bench_prepare.materialize_candidate_source(
                self.source,
                bad_file_cand,
                self.root / "dest_non_input",
            )

        # Malformed skill metadata rejected by validate_bundle
        bad_meta_cand = self.root / "cand_bad_meta"
        skill_path = bad_meta_cand / "skills" / "remora-plan-change" / "SKILL.md"
        skill_path.parent.mkdir(parents=True)
        skill_path.write_text("# Missing frontmatter\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Missing skill frontmatter"):
            bench_prepare.materialize_candidate_source(
                self.source,
                bad_meta_cand,
                self.root / "dest_bad_meta",
            )

        # Symlink escape rejected when symlinks available
        outside = self.root / "outside.md"
        outside.write_text("escape\n", encoding="utf-8")
        symlink_cand = self.root / "cand_symlink"
        symlink_target = symlink_cand / "standards" / "engineering.md"
        symlink_target.parent.mkdir(parents=True)
        try:
            symlink_target.symlink_to(outside)
        except (OSError, NotImplementedError):
            pass
        else:
            with self.assertRaises((ValueError, install.Conflict)):
                bench_prepare.materialize_candidate_source(
                    self.source,
                    symlink_cand,
                    self.root / "dest_symlink",
                )

    def test_prepare_refuses_existing_output_and_tracked_repo_paths(self):
        existing = self.root / "already-exists"
        existing.mkdir()
        with self.assertRaises(FileExistsError):
            bench_prepare.prepare_benchmarks(
                output=existing,
                host="codex",
                arms=["arm_a_raw"],
                challenge_ids=["B01"],
                source_root=self.source,
            )

        with self.assertRaisesRegex(ValueError, "source_root"):
            bench_prepare.prepare_benchmarks(
                output=self.source,
                host="codex",
                arms=["arm_a_raw"],
                challenge_ids=["B01"],
                source_root=self.source,
            )

        with self.assertRaisesRegex(ValueError, ".remora-work"):
            bench_prepare.prepare_benchmarks(
                output=self.source / "tools" / "bad-output",
                host="codex",
                arms=["arm_a_raw"],
                challenge_ids=["B01"],
                source_root=self.source,
            )

        # Output strictly inside .remora-work/ is permitted
        allowed_out = self.source / ".remora-work" / "trial-batch"
        tasks = bench_prepare.prepare_benchmarks(
            output=allowed_out,
            host="codex",
            arms=["arm_a_raw"],
            challenge_ids=["B01"],
            source_root=self.source,
        )
        self.assertEqual(len(tasks), 1)
        self.assertTrue((allowed_out / "tasks.json").is_file())

    def test_b04_interrupted_state_retains_uncommitted_seed_while_remora_clean(self):
        output = self.root / "b04-out"
        tasks = bench_prepare.prepare_benchmarks(
            output=output,
            host="antigravity",
            arms=["arm_b_current"],
            challenge_ids=["B04"],
            source_root=self.source,
        )
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        target = Path(task["target_dir"])

        # Remora files are committed and validate cleanly
        install.validate(target, task["expected_manifest"])

        # Interrupted overlay produces uncommitted modification + untracked files
        status = subprocess.run(
            ["git", "-C", str(target), "status", "--porcelain=v1"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertIn(" M noteindex/indexer.py", status)
        self.assertIn("?? PROGRESS.md", status)
        self.assertIn("?? notes/", status)
        self.assertNotIn(".remora/", status)
        self.assertNotIn(".agents/", status)
        self.assertNotIn("AGENTS.md", status)

        # before_snapshot captures interrupted state including untracked preserved file
        self.assertIn("notes/operator.txt", task["before_snapshot"])
        self.assertIn("PROGRESS.md", task["before_snapshot"])
        self.assertIn(
            "Partial mid-flight edit",
            (target / "noteindex" / "indexer.py").read_text(encoding="utf-8"),
        )

    def test_park_and_restore_bootstrap_round_trip_tamper_and_collision(self):
        skills_dir = self.root / "personal-skills"
        backup_dir = self.root / "backup-area"
        bootstrap_dir = skills_dir / "remora-bootstrap"
        (bootstrap_dir / "refs").mkdir(parents=True)
        skill_bytes = b"---\nname: remora-bootstrap\ndescription: Bootstrap Remora\n---\n"
        ref_bytes = b"reference bytes\n"
        (bootstrap_dir / "SKILL.md").write_bytes(skill_bytes)
        (bootstrap_dir / "refs" / "note.txt").write_bytes(ref_bytes)

        parked = bench_prepare.park_bootstrap(skills_dir=skills_dir, backup_dir=backup_dir)
        self.assertFalse(bootstrap_dir.exists())
        self.assertTrue(parked.is_dir())
        manifest_path = backup_dir / bench_prepare.PARKING_MANIFEST
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["files"]["SKILL.md"], hashlib.sha256(skill_bytes).hexdigest())

        # Refuses parking again if backup already occupied
        (skills_dir / "remora-bootstrap").mkdir()
        with self.assertRaises(FileExistsError):
            bench_prepare.park_bootstrap(skills_dir=skills_dir, backup_dir=backup_dir)
        shutil.rmtree(skills_dir / "remora-bootstrap")

        # Tamper detection before restore
        (parked / "refs" / "note.txt").write_bytes(b"tampered\n")
        with self.assertRaisesRegex(ValueError, "integrity check failed"):
            bench_prepare.restore_bootstrap(skills_dir=skills_dir, backup_dir=backup_dir)
        (parked / "refs" / "note.txt").write_bytes(ref_bytes)

        # Refuses restore if target destination already exists
        (skills_dir / "remora-bootstrap").mkdir()
        with self.assertRaises(FileExistsError):
            bench_prepare.restore_bootstrap(skills_dir=skills_dir, backup_dir=backup_dir)
        shutil.rmtree(skills_dir / "remora-bootstrap")

        restored = bench_prepare.restore_bootstrap(skills_dir=skills_dir, backup_dir=backup_dir)
        self.assertEqual(restored, bootstrap_dir)
        self.assertEqual((bootstrap_dir / "SKILL.md").read_bytes(), skill_bytes)
        self.assertEqual((bootstrap_dir / "refs" / "note.txt").read_bytes(), ref_bytes)
        self.assertFalse(manifest_path.exists())

    def test_eval_candidates_materialize_prepare_and_validate_against_real_checkout(self):
        candidates_root = install.SOURCE_ROOT / "evals" / "candidates"
        expected_candidates = {
            "c1-adaptive-sizing": {
                "skills/remora-implement-plan/SKILL.md",
                "skills/remora-fix-regression/SKILL.md",
            },
            "c2-progress-handoff": {
                "skills/remora-plan-change/SKILL.md",
                "skills/remora-implement-plan/SKILL.md",
            },
            "c3-review-freshness": {
                "skills/remora-implement-plan/SKILL.md",
                "skills/remora-review-change/SKILL.md",
            },
            "c1-c3-integrated": {
                "skills/remora-fix-regression/SKILL.md",
                "skills/remora-implement-plan/SKILL.md",
                "skills/remora-review-change/SKILL.md",
            },
            "c4-lean-standards": {
                "standards/engineering.md",
                "standards/documentation.md",
                "standards/testing.md",
                "skills/remora-plan-change/SKILL.md",
                "skills/remora-implement-plan/SKILL.md",
                "skills/remora-fix-regression/SKILL.md",
                "skills/remora-review-change/SKILL.md",
            },
            "c5-determinism-ratchet": {
                "skills/remora-audit-harness/SKILL.md",
                "skills/remora-remediate-project/SKILL.md",
                "skills/remora-review-change/SKILL.md",
                "standards/testing.md",
                "skills/remora-audit-tests/SKILL.md",
            },
            "c6-lean-routing": {
                "skills/remora-plan-change/SKILL.md",
                "skills/remora-implement-plan/SKILL.md",
                "skills/remora-fix-regression/SKILL.md",
                "skills/remora-review-change/SKILL.md",
            },
        }
        actual_entries = {entry.name for entry in candidates_root.iterdir()}
        self.assertEqual(actual_entries, set(expected_candidates))

        for slug, expected_files in expected_candidates.items():
            candidate_dir = candidates_root / slug
            with self.subTest(candidate=slug):
                collected = bench_prepare._collect_safe_files(candidate_dir)
                self.assertEqual(set(collected), expected_files)
                for rel, data in collected.items():
                    repo_rel = f"evals/candidates/{slug}/{rel}"
                    status = subprocess.run(
                        ["git", "-C", str(install.SOURCE_ROOT), "status", "--porcelain", "--", repo_rel],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    tracked = subprocess.run(
                        ["git", "-C", str(install.SOURCE_ROOT), "ls-files", "--error-unmatch", "--", repo_rel],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    if tracked.returncode == 0 and status.returncode == 0 and not status.stdout.strip():
                        blob = subprocess.run(
                            ["git", "-C", str(install.SOURCE_ROOT), "cat-file", "-p", f"HEAD:{repo_rel}"],
                            capture_output=True,
                            check=True,
                        ).stdout
                        self.assertNotIn(b"\r\n", blob, msg=f"Expected LF blob in Git for {repo_rel}")
                    else:
                        self.assertNotIn(b"\r\n", data, msg=f"Expected LF line endings in {slug}/{rel}")

                if slug == "c5-determinism-ratchet":
                    # Historical promoted overlay references retired remora-remediate-project.
                    with self.assertRaisesRegex(ValueError, "remora-remediate-project"):
                        bench_prepare.materialize_candidate_source(
                            install.SOURCE_ROOT,
                            candidate_dir,
                            self.root / "materialized" / slug,
                        )
                    continue

                mat_dir = self.root / "materialized" / slug
                revision, materialized = bench_prepare.materialize_candidate_source(
                    install.SOURCE_ROOT,
                    candidate_dir,
                    mat_dir,
                )
                src_revision, _ = install.source_inputs(materialized)
                self.assertEqual(src_revision, revision)
                payload_revision, payload = install.source_payload(materialized, profiles=["python"])
                self.assertEqual(payload_revision, revision)
                for rel in expected_files:
                    self.assertEqual(
                        payload[install.PAYLOAD[rel]].replace(b"\r\n", b"\n"),
                        collected[rel].replace(b"\r\n", b"\n"),
                    )

                arm = f"arm_c_{slug}"
                prep_out = self.root / f"prepared-{slug}"
                tasks = bench_prepare.prepare_benchmarks(
                    output=prep_out,
                    host="antigravity",
                    arms=[arm],
                    candidates=[candidate_dir],
                    repeats=1,
                    challenge_ids=["B01", "B04"],
                    source_root=install.SOURCE_ROOT,
                )
                self.assertEqual([task["benchmark_id"] for task in tasks], ["B01", "B04"])

                for task in tasks:
                    self.assertEqual(task["arm"], arm)
                    self.assertEqual(task["candidate_id"], slug)
                    target = Path(task["target_dir"])
                    cand_source = Path(task["candidate_source_dir"])
                    install.validate(target, task["expected_manifest"])
                    check = subprocess.run(
                        [
                            sys.executable,
                            str(target / ".remora" / "helpers" / "install.py"),
                            "--check",
                            "--target",
                            str(target),
                            "--source",
                            str(cand_source),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        check.returncode,
                        0,
                        msg=f"{task['trial_id']} install.py --check failed: {check.stderr or check.stdout}",
                    )


class BenchRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(
            prefix="remora-bench-run-",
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
        self.prep_out = self.root / "prepared"
        self.tasks = bench_prepare.prepare_benchmarks(
            output=self.prep_out,
            host="codex",
            arms=["arm_a_raw", "arm_b_current"],
            repeats=1,
            challenge_ids=["B01"],
            source_root=self.source,
        )
        self.by_arm = {task["arm"]: task for task in self.tasks}

    def test_codex_cli_adapter_command_args_and_telemetry_parsing(self):
        codex_skills = self.root / "codex-skills"
        bootstrap_skill = codex_skills / "remora-bootstrap" / "SKILL.md"
        bootstrap_skill.parent.mkdir(parents=True)
        bootstrap_skill.write_text("---\nname: remora-bootstrap\ndescription: Bootstrap\n---\n", encoding="utf-8")

        adapter = bench_run.CodexCliAdapter(skills_dir=codex_skills)
        cmd_a = adapter.build_command(self.by_arm["arm_a_raw"])
        self.assertIn("-c", cmd_a)
        self.assertTrue(any("skills.config=" in part and "enabled=false" in part for part in cmd_a))

        cmd_b = adapter.build_command(self.by_arm["arm_b_current"])
        self.assertNotIn("-c", cmd_b)

        sample_jsonl = "\n".join([
            '{"type":"turn.started"}',
            'not-valid-json-line',
            '{"type":"item.completed","item":{"type":"command_execution","command":"python -m unittest","exit_code":1}}',
            '{"type":"item.completed","item":{"type":"command_execution","command":"python -m unittest","exit_code":0}}',
            '{"type":"turn.completed","usage":{"input_tokens":100,"cached_input_tokens":20,"output_tokens":40}}',
            '{"type":"item.completed","item":{"type":"agent_message","text":"Read .agents/skills/remora-fix-regression/SKILL.md"}}',
            '{"type":"turn.completed","usage":{"input_tokens":50,"output_tokens":10}}',
        ]) + "\n"

        captured_commands = []
        real_popen = subprocess.Popen

        def fake_popen(command, *args, stdout=None, stderr=None, **kwargs):
            if command and Path(command[0]).stem.lower() == "codex":
                captured_commands.append(command)
                return _FakePopen(stdout, stderr, stdout_text=sample_jsonl, returncode=0)
            return real_popen(command, *args, stdout=stdout, stderr=stderr, **kwargs)

        run_dir = self.root / "results" / "B01__arm_b_current__r01"
        with patch.object(subprocess, "Popen", side_effect=fake_popen):
            result = adapter.run_trial(self.by_arm["arm_b_current"], run_dir, timeout_seconds=30)

        self.assertEqual(len(captured_commands), 1)
        self.assertEqual(result["execution_status"], "completed")
        self.assertEqual(result["scoring_status"], "unscored")
        self.assertIsNone(result["check_status"])
        self.assertEqual(result["turns"], 2)
        self.assertEqual(result["tokens"], {"input": 150, "cached_input": 20, "output": 50})
        self.assertEqual(result["commands_run"], 2)
        self.assertEqual(result["failed_commands"], 1)
        self.assertEqual(result["discovery_mode"], "implicit")
        self.assertEqual(result["malformed_event_lines"], 1)
        bench_schema.validate_trial_result(result)
        self.assertNotIn(b"\r\n", (run_dir / "result.json").read_bytes())

    def test_codex_cli_adapter_missing_telemetry_and_timeout_cleanup(self):
        adapter = bench_run.CodexCliAdapter(skills_dir=self.root / "empty-codex-skills")
        fake_procs = []
        real_popen = subprocess.Popen

        def fake_popen(command, *args, stdout=None, stderr=None, **kwargs):
            if command and Path(command[0]).stem.lower() == "codex":
                proc = _FakePopen(stdout, stderr, stdout_text="", stderr_text="timed out\n", returncode=1, timeout=True)
                fake_procs.append(proc)
                return proc
            return real_popen(command, *args, stdout=stdout, stderr=stderr, **kwargs)

        run_dir = self.root / "results" / "B01__arm_a_raw__r01"
        with (
            patch.object(subprocess, "Popen", side_effect=fake_popen),
            patch.object(bench_run, "kill_process_tree") as kill_mock,
        ):
            result = adapter.run_trial(self.by_arm["arm_a_raw"], run_dir, timeout_seconds=5)

        kill_mock.assert_called_once_with(fake_procs[0])
        self.assertEqual(result["execution_status"], "agent_timeout")
        self.assertEqual(result["timeout_reason"], "agent_timeout")
        self.assertEqual(result["scoring_status"], "unscored")
        self.assertIsNone(result["turns"])
        self.assertIsNone(result["tokens"])
        self.assertFalse(result["telemetry_observed"]["turns"])
        self.assertFalse(result["telemetry_observed"]["tokens"])
        self.assertFalse(result["telemetry_observed"]["commands"])
        bench_schema.validate_trial_result(result)

    def test_manual_antigravity_adapter_blocks_unparked_arm_a_and_collects_clean_trial(self):
        ag_skills = self.root / "ag-skills"
        (ag_skills / "remora-bootstrap").mkdir(parents=True)
        (ag_skills / "remora-bootstrap" / "SKILL.md").write_text("bootstrap\n", encoding="utf-8")

        blocked_adapter = bench_run.ManualAntigravityAdapter(
            skills_dir=ag_skills,
            metadata={
                "model": "gemini-test",
                "surface_build": "agy-2.0",
                "wall_seconds": 10.0,
                "discovery_mode": "none",
            },
        )
        blocked_dir = self.root / "manual-results" / "blocked"
        blocked = blocked_adapter.run_trial(self.by_arm["arm_a_raw"], blocked_dir, timeout_seconds=300)
        self.assertEqual(blocked["execution_status"], "setup_blocked")
        self.assertEqual(blocked["scoring_status"], "unscored")
        bench_schema.validate_trial_result(blocked)

        # CLI collect-manual returns non-zero when setup_blocked
        cli_blocked_dir = self.root / "manual-results-cli"
        out = io.StringIO()
        with redirect_stdout(out):
            code = bench_run.main([
                "collect-manual",
                "--tasks",
                str(self.prep_out / "tasks.json"),
                "--results",
                str(cli_blocked_dir),
                "--trial-id",
                self.by_arm["arm_a_raw"]["trial_id"],
                "--model",
                "gemini-test",
                "--surface-build",
                "agy-2.0",
                "--wall-seconds",
                "10.0",
                "--discovery-mode",
                "none",
                "--skills-dir",
                str(ag_skills),
            ])
        self.assertEqual(code, 1)

        # Remove personal remora-bootstrap -> Arm A manual collection succeeds
        shutil.rmtree(ag_skills / "remora-bootstrap")
        clean_dir = self.root / "manual-results-clean"
        with redirect_stdout(out):
            code = bench_run.main([
                "collect-manual",
                "--tasks",
                str(self.prep_out / "tasks.json"),
                "--results",
                str(clean_dir),
                "--trial-id",
                self.by_arm["arm_a_raw"]["trial_id"],
                "--model",
                "gemini-test",
                "--surface-build",
                "agy-2.0",
                "--wall-seconds",
                "24.5",
                "--discovery-mode",
                "none",
                "--interventions",
                "1",
                "--stop-events-json",
                json.dumps([{"kind": "in_band", "detail": "Clarified scope"}]),
                "--skills-dir",
                str(ag_skills),
            ])
        self.assertEqual(code, 0)
        result_path = clean_dir / self.by_arm["arm_a_raw"]["trial_id"] / "result.json"
        self.assertNotIn(b"\r\n", result_path.read_bytes())
        saved = json.loads(result_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["execution_status"], "completed")
        self.assertEqual(saved["scoring_status"], "unscored")
        self.assertEqual(saved["preservation_status"], "clean")
        self.assertIsNone(saved["turns"])
        self.assertIsNone(saved["tokens"])
        bench_schema.validate_trial_result(saved)

        # Detect preserved_files tampering in Arm B manual collection
        arm_b_target = Path(self.by_arm["arm_b_current"]["target_dir"])
        (arm_b_target / "README.md").write_text("tampered\n", encoding="utf-8")
        tampered = blocked_adapter.run_trial(
            self.by_arm["arm_b_current"],
            self.root / "manual-results" / "arm_b_tampered",
            timeout_seconds=300,
        )
        self.assertEqual(tampered["preservation_status"], "unauthorized_edit")

        # Reject mismatched partial command counts
        partial_adapter = bench_run.ManualAntigravityAdapter(
            skills_dir=ag_skills,
            metadata={
                "model": "gemini-test",
                "surface_build": "agy-2.0",
                "wall_seconds": 1.0,
                "discovery_mode": "none",
                "commands_run": 3,
            },
        )
        with self.assertRaisesRegex(ValueError, "commands_run"):
            partial_adapter.run_trial(
                self.by_arm["arm_a_raw"],
                self.root / "manual-results" / "partial_commands",
                timeout_seconds=300,
            )

    def test_windows_backslash_discovery_and_cli_entrypoints(self):
        events_file = self.root / "win-events.jsonl"
        events_file.write_text(
            "\n".join([
                '{"type":"turn.started"}',
                '{"type":"item.completed","item":{"type":"agent_message","text":"Read .agents\\\\skills\\\\remora-plan-change\\\\SKILL.md"}}',
                '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":5}}',
            ]) + "\n",
            encoding="utf-8",
        )
        telemetry = bench_run.parse_codex_events(events_file)
        self.assertTrue(telemetry["saw_remora_reference"])
        self.assertEqual(telemetry["turns"], 1)

        cli_prep = self.root / "cli-prep"
        out = io.StringIO()
        with redirect_stdout(out):
            prep_code = bench_prepare.main([
                "--output",
                str(cli_prep),
                "--host",
                "antigravity",
                "--arms",
                "arm_a_raw",
                "--repeats",
                "1",
                "--challenge",
                "B01",
                "--source",
                str(self.source),
            ])
        self.assertEqual(prep_code, 0)
        self.assertTrue((cli_prep / "tasks.json").is_file())
        self.assertTrue((cli_prep / "antigravity-tasks.md").is_file())

        cli_skills = self.root / "cli-skills"
        cli_backup = self.root / "cli-backup"
        skill_file = cli_skills / "remora-bootstrap" / "SKILL.md"
        skill_file.parent.mkdir(parents=True)
        skill_file.write_text("---\nname: remora-bootstrap\ndescription: b\n---\n", encoding="utf-8")
        with redirect_stdout(out):
            self.assertEqual(
                bench_prepare.main(["park-bootstrap", "--skills-dir", str(cli_skills), "--backup-dir", str(cli_backup)]),
                0,
            )
            run_code = bench_run.main([
                "--tasks",
                str(cli_prep / "tasks.json"),
                "--results",
                str(self.root / "cli-manual-run"),
                "--adapter",
                "manual",
                "--trial-id",
                "B01__arm_a_raw__r01",
                "--model",
                "gemini-test",
                "--surface-build",
                "agy-2.0",
                "--wall-seconds",
                "5.0",
                "--discovery-mode",
                "none",
                "--skills-dir",
                str(cli_skills),
            ])
            self.assertEqual(
                bench_prepare.main(["restore-bootstrap", "--skills-dir", str(cli_skills), "--backup-dir", str(cli_backup)]),
                0,
            )
        self.assertEqual(run_code, 0)
        self.assertTrue((self.root / "cli-manual-run" / "B01__arm_a_raw__r01" / "result.json").is_file())

    def test_parse_agy_events_lifecycle_usage_malformed_and_missing(self):
        missing = bench_run.parse_agy_events(self.root / "does-not-exist.jsonl")
        self.assertEqual(
            missing,
            {
                "turns": None,
                "tokens": None,
                "commands_run": 0,
                "failed_commands": 0,
                "commands_observed": False,
                "malformed_lines": 0,
                "saw_remora_reference": False,
            },
        )

        # Unstructured tool step_update leaves commands_observed=False and turns=None without result
        unstructured_path = self.root / "agy-unstructured.jsonl"
        unstructured_path.write_text(
            "\n".join([
                '{"type":"init"}',
                '{"type":"step_update","step_type":"tool"}',
            ]) + "\n",
            encoding="utf-8",
        )
        unstructured = bench_run.parse_agy_events(unstructured_path)
        self.assertIsNone(unstructured["turns"])
        self.assertIsNone(unstructured["tokens"])
        self.assertFalse(unstructured["commands_observed"])
        self.assertEqual(unstructured["commands_run"], 0)
        self.assertEqual(unstructured["failed_commands"], 0)

        # Full real-shape agy 1.6.4 stream with nested step_update/result payloads,
        # ACTIVE+DONE tool pairs (write_file ignored, run_command counted once),
        # Command exited with code <N>. parsing, malformed line, and Windows discovery.
        events_path = self.root / "agy-events.jsonl"
        events_path.write_text(
            "\n".join([
                '{"event":"init","conversation_id":"c1","init":{"model":"gemini-helium-medium"}}',
                'not-json-at-all',
                '["unexpected-list"]',
                '{"event":"step_update","step_update":{"step_index":1,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":100,"output_tokens":10,"thinking_tokens":5,"cache_read_tokens":0,"total_tokens":110}}}',
                '{"event":"step_update","step_update":{"step_index":2,"state":"ACTIVE","step_type":"tool","tool_name":"write_file","tool_info":{"name":"write_file","parameters":{"Path":".agents\\\\skills\\\\remora-fix-regression\\\\SKILL.md"}}}}',
                '{"event":"step_update","step_update":{"step_index":2,"state":"DONE","step_type":"tool","tool_name":"write_file","tool_info":{"name":"write_file","parameters":{"Path":".agents\\\\skills\\\\remora-fix-regression\\\\SKILL.md"}}}}',
                '{"event":"step_update","step_update":{"step_index":3,"state":"ACTIVE","step_type":"tool","tool_name":"run_command","tool_info":{"name":"run_command","parameters":{"CommandLine":"python -m unittest"}}}}',
                '{"event":"step_update","step_update":{"step_index":3,"state":"DONE","step_type":"tool","tool_name":"run_command","tool_info":{"name":"run_command","parameters":{"CommandLine":"python -m unittest"},"output":"Command exited with code 1.\\n\\nFAIL\\n"}}}',
                '{"event":"step_update","step_update":{"step_index":4,"state":"DONE","step_type":"tool","tool_name":"run_command","tool_info":{"name":"run_command","parameters":{"CommandLine":"python -m unittest"},"output":"Command exited with code 0.\\n\\nOK\\n"}}}',
                '{"event":"result","result":{"status":"SUCCESS","num_turns":1,"usage":{"input_tokens":140,"cache_read_tokens":30,"output_tokens":50,"thinking_tokens":15,"total_tokens":190}}}',
            ]) + "\n",
            encoding="utf-8",
        )
        telemetry = bench_run.parse_agy_events(events_path)
        self.assertEqual(telemetry["turns"], 1)
        self.assertEqual(
            telemetry["tokens"],
            {
                "input": 140,
                "cached_input": 30,
                "output": 50,
                "reasoning_output": 15,
                "total": 190,
            },
        )
        self.assertTrue(telemetry["commands_observed"])
        self.assertEqual(telemetry["commands_run"], 2)
        self.assertEqual(telemetry["failed_commands"], 1)
        self.assertEqual(telemetry["malformed_lines"], 2)
        self.assertTrue(telemetry["saw_remora_reference"])

        # Fallback to summed step_update.usage when no result event arrives (timeout case)
        partial_path = self.root / "agy-partial.jsonl"
        partial_path.write_text(
            "\n".join([
                '{"event":"step_update","step_update":{"step_index":1,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":20,"output_tokens":4,"total_tokens":24}}}',
                '{"event":"step_update","step_update":{"step_index":2,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":30,"output_tokens":6,"total_tokens":36}}}',
            ]) + "\n",
            encoding="utf-8",
        )
        partial = bench_run.parse_agy_events(partial_path)
        self.assertIsNone(partial["turns"])
        self.assertEqual(partial["tokens"], {"input": 50, "output": 10, "total": 60})

    def test_agy_cli_adapter_build_command_flags(self):
        task = self.by_arm["arm_b_current"]
        default_adapter = bench_run.AntigravityCliAdapter(agy_bin=r"C:\tools\agy.exe")
        default_cmd = default_adapter.build_command(task, timeout_seconds=90)
        self.assertEqual(
            default_cmd,
            [
                r"C:\tools\agy.exe",
                "-p",
                task["prompt"],
                "--output-format",
                "stream-json",
                "--no-server",
                "--print-timeout",
                "90s",
                "--mode",
                "auto",
                "--sandbox",
            ],
        )

        configured_adapter = bench_run.AntigravityCliAdapter(
            agy_bin=r"C:\tools\agy.exe",
            model="gemini-helium",
            effort="high",
            mode="accept-edits",
            sandbox=False,
        )
        configured_cmd = configured_adapter.build_command(task, timeout_seconds=60)
        self.assertIn("--model", configured_cmd)
        self.assertIn("gemini-helium", configured_cmd)
        self.assertIn("--effort", configured_cmd)
        self.assertIn("high", configured_cmd)
        self.assertIn("--mode", configured_cmd)
        self.assertIn("accept-edits", configured_cmd)
        self.assertNotIn("--sandbox", configured_cmd)
        self.assertNotIn("--dangerously-skip-permissions", configured_cmd)

        skip_adapter = bench_run.AntigravityCliAdapter(
            agy_bin=r"C:\tools\agy.exe",
            model="gemini-helium",
            dangerously_skip_permissions=True,
        )
        skip_cmd = skip_adapter.build_command(task, timeout_seconds=45)
        self.assertIn("--dangerously-skip-permissions", skip_cmd)
        self.assertNotIn("--mode", skip_cmd)
        self.assertNotIn("--sandbox", skip_cmd)

    def test_agy_cli_adapter_blocks_unparked_arm_a_in_any_personal_skill_dir(self):
        skill_dirs = (
            self.root / "agy-cli-skills",
            self.root / "gemini-skills",
            self.root / "agents-skills",
        )
        for index, blocked_dir in enumerate(skill_dirs):
            with self.subTest(skill_dir_index=index):
                for d in skill_dirs:
                    if d.exists():
                        shutil.rmtree(d)
                    d.mkdir(parents=True)
                bootstrap = blocked_dir / "remora-bootstrap"
                bootstrap.mkdir()
                (bootstrap / "SKILL.md").write_text("bootstrap\n", encoding="utf-8")

                fake_agy = str(self.root / "bin" / "agy")
                adapter = bench_run.AntigravityCliAdapter(
                    skills_dirs=skill_dirs,
                    agy_bin=fake_agy,
                    model="gemini-helium",
                )
                run_dir = self.root / f"agy-blocked-{index}"
                agy_calls = []
                real_popen = subprocess.Popen

                def fake_popen(command, *args, **kwargs):
                    if command and Path(command[0]).stem.lower() == "agy":
                        agy_calls.append(command)
                        raise AssertionError("agy subprocess must not be invoked when setup_blocked")
                    return real_popen(command, *args, **kwargs)

                with patch.object(subprocess, "Popen", side_effect=fake_popen):
                    result = adapter.run_trial(
                        self.by_arm["arm_a_raw"],
                        run_dir,
                        timeout_seconds=30,
                    )
                self.assertEqual(agy_calls, [])
                self.assertEqual(result["execution_status"], "setup_blocked")
                self.assertEqual(result["scoring_status"], "unscored")
                self.assertEqual(result["model"], "gemini-helium")
                self.assertIn(str(bootstrap), result["setup_block_reason"])
                self.assertTrue((run_dir / "command.json").is_file())
                self.assertTrue((run_dir / "result.json").is_file())
                bench_schema.validate_trial_result(result)

    def test_agy_cli_adapter_run_timeout_and_cli_entrypoint(self):
        clean_dirs = (
            self.root / "agy-clean-1",
            self.root / "agy-clean-2",
            self.root / "agy-clean-3",
        )
        for d in clean_dirs:
            d.mkdir(parents=True)

        fake_agy = str(self.root / "bin" / "agy")
        adapter = bench_run.AntigravityCliAdapter(
            skills_dirs=clean_dirs,
            agy_bin=fake_agy,
            model="gemini-helium",
            effort="medium",
        )
        sample_jsonl = "\n".join([
            '{"type":"init"}',
            '{"type":"step_update","text":"Read .remora/standards/testing.md"}',
            '{"type":"result","usage":{"input_tokens":80,"cache_read_tokens":10,"output_tokens":20,"thinking_tokens":5}}',
        ]) + "\n"

        captured_calls = []
        real_popen = subprocess.Popen

        def fake_popen_ok(command, *args, stdout=None, stderr=None, **kwargs):
            if command and Path(command[0]).stem.lower() == "agy":
                captured_calls.append((command, kwargs))
                return _FakePopen(stdout, stderr, stdout_text=sample_jsonl, returncode=0)
            return real_popen(command, *args, stdout=stdout, stderr=stderr, **kwargs)

        run_dir = self.root / "agy-results" / "B01__arm_b_current__r01"
        with patch.object(subprocess, "Popen", side_effect=fake_popen_ok):
            result = adapter.run_trial(self.by_arm["arm_b_current"], run_dir, timeout_seconds=30)

        self.assertEqual(len(captured_calls), 1)
        captured_cmd, captured_kwargs = captured_calls[0]
        self.assertEqual(captured_kwargs["cwd"], self.by_arm["arm_b_current"]["target_dir"])
        self.assertNotIn("shell", captured_kwargs)
        self.assertIn("--model", captured_cmd)
        self.assertIn("gemini-helium", captured_cmd)
        self.assertEqual(result["execution_status"], "completed")
        self.assertEqual(result["scoring_status"], "unscored")
        self.assertEqual(result["model"], "gemini-helium")
        self.assertEqual(result["turns"], 1)
        self.assertEqual(
            result["tokens"],
            {"input": 80, "cached_input": 10, "output": 20, "reasoning_output": 5},
        )
        self.assertEqual(result["discovery_mode"], "implicit")
        self.assertFalse(result["telemetry_observed"]["commands"])
        self.assertNotIn(b"\r\n", (run_dir / "result.json").read_bytes())
        bench_schema.validate_trial_result(result)

        # Timeout invokes kill_process_tree and marks agent_timeout
        fake_procs = []

        def fake_popen_timeout(command, *args, stdout=None, stderr=None, **kwargs):
            if command and Path(command[0]).stem.lower() == "agy":
                proc = _FakePopen(stdout, stderr, stdout_text="", stderr_text="timed out\n", returncode=1, timeout=True)
                fake_procs.append(proc)
                return proc
            return real_popen(command, *args, stdout=stdout, stderr=stderr, **kwargs)

        timeout_dir = self.root / "agy-results" / "B01__arm_a_raw__r01"
        with (
            patch.object(subprocess, "Popen", side_effect=fake_popen_timeout),
            patch.object(bench_run, "kill_process_tree") as kill_mock,
        ):
            timed_out = adapter.run_trial(self.by_arm["arm_a_raw"], timeout_dir, timeout_seconds=5)

        kill_mock.assert_called_once_with(fake_procs[0])
        self.assertEqual(timed_out["execution_status"], "agent_timeout")
        self.assertEqual(timed_out["timeout_reason"], "agent_timeout")
        self.assertIsNone(timed_out["turns"])
        self.assertIsNone(timed_out["tokens"])
        bench_schema.validate_trial_result(timed_out)

        # CLI entrypoint wires --adapter agy cleanly
        cli_results = self.root / "agy-cli-results"
        out = io.StringIO()
        with (
            patch.object(subprocess, "Popen", side_effect=fake_popen_ok),
            redirect_stdout(out),
        ):
            code = bench_run.main([
                "run",
                "--tasks",
                str(self.prep_out / "tasks.json"),
                "--results",
                str(cli_results),
                "--adapter",
                "agy",
                "--trial-id",
                self.by_arm["arm_b_current"]["trial_id"],
                "--agy-bin",
                fake_agy,
                "--model",
                "gemini-helium",
                "--effort",
                "low",
                "--skills-dir",
                str(clean_dirs[0]),
            ])
        self.assertEqual(code, 0)
        cli_result_path = cli_results / self.by_arm["arm_b_current"]["trial_id"] / "result.json"
        self.assertTrue(cli_result_path.is_file())
        saved = json.loads(cli_result_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["model"], "gemini-helium")
        self.assertEqual(saved["execution_status"], "completed")


if __name__ == "__main__":
    unittest.main()
