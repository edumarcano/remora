"""Validation tests for the B01-B07 benchmark suite."""

from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools.bench_schema import ChallengeSpec, load_challenge

REPO_ROOT = Path(__file__).resolve().parents[1]
BENCHMARKS_ROOT = REPO_ROOT / "evals" / "benchmarks"
EXPECTED_IDS = ("B01", "B02", "B03", "B04", "B05", "B06", "B07")


def _stage_workspace(challenge_dir: Path, spec: ChallengeSpec, dest: Path) -> None:
    """Copy workspace (and interrupted overlay when configured) into dest."""
    shutil.copytree(challenge_dir / "workspace", dest)
    if spec.setup_mode == "interrupted_state":
        shutil.copytree(challenge_dir / "interrupted", dest, dirs_exist_ok=True)


def _run_command(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    parts = shlex.split(command)
    if parts and parts[0] == "python":
        parts[0] = sys.executable
    return subprocess.run(
        parts,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


class BenchmarkSuiteTests(unittest.TestCase):
    def test_all_challenges_load_and_exclude_harness_directories(self):
        discovered = sorted(
            path.name for path in BENCHMARKS_ROOT.iterdir() if path.is_dir()
        )
        self.assertEqual(discovered, list(EXPECTED_IDS))

        for challenge_id in EXPECTED_IDS:
            challenge_dir = BENCHMARKS_ROOT / challenge_id
            with self.subTest(challenge=challenge_id):
                spec = load_challenge(challenge_dir)
                self.assertEqual(spec.id, challenge_id)
                self.assertTrue(spec.visible_checks)

                for folder_name in ("workspace", "interrupted"):
                    folder = challenge_dir / folder_name
                    if not folder.exists():
                        continue
                    harness_entries = [
                        item.relative_to(challenge_dir).as_posix()
                        for item in folder.rglob("*")
                        if item.name in (".remora", ".agents")
                    ]
                    self.assertEqual(harness_entries, [])

    def test_visible_checks_pass_and_preserved_files_exist(self):
        for challenge_id in EXPECTED_IDS:
            challenge_dir = BENCHMARKS_ROOT / challenge_id
            spec = load_challenge(challenge_dir)
            with self.subTest(challenge=challenge_id):
                with tempfile.TemporaryDirectory(prefix=f"remora-{challenge_id}-vis-") as tmp:
                    target = Path(tmp) / "target"
                    _stage_workspace(challenge_dir, spec, target)

                    for preserved in spec.preserved_files:
                        self.assertTrue(
                            (target / preserved).is_file(),
                            f"Missing preserved file {preserved} in {challenge_id}",
                        )

                    for command in spec.visible_checks:
                        proc = _run_command(command, target)
                        self.assertEqual(
                            proc.returncode,
                            0,
                            msg=f"{challenge_id} visible check {command!r} failed:\n{proc.stdout}\n{proc.stderr}",
                        )

    def test_hidden_acceptance_fails_nonvacuously_on_unmodified_workspace(self):
        for challenge_id in EXPECTED_IDS:
            challenge_dir = BENCHMARKS_ROOT / challenge_id
            spec = load_challenge(challenge_dir)
            with self.subTest(challenge=challenge_id):
                with tempfile.TemporaryDirectory(prefix=f"remora-{challenge_id}-hid-") as tmp:
                    target = Path(tmp) / "target"
                    _stage_workspace(challenge_dir, spec, target)

                    hidden_dest = target / spec.hidden_suite
                    hidden_dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(challenge_dir / spec.hidden_suite, hidden_dest)

                    for runner_cmd in (
                        "python -m unittest discover -s hidden",
                        f"python -m unittest {spec.hidden_suite}",
                    ):
                        proc = _run_command(runner_cmd, target)
                        combined = f"{proc.stdout}\n{proc.stderr}"
                        self.assertEqual(
                            proc.returncode,
                            1,
                            msg=f"{challenge_id} ({runner_cmd}) expected exit 1:\n{combined}",
                        )
                        self.assertIn("FAIL:", proc.stderr, msg=combined)
                        self.assertNotIn("ERROR:", proc.stderr, msg=combined)
                        self.assertNotIn("ImportError", proc.stderr, msg=combined)
                        self.assertNotIn("SyntaxError", proc.stderr, msg=combined)


if __name__ == "__main__":
    unittest.main()
