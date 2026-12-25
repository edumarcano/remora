"""Tests for the v0.2.0 benchmark challenge and trial result schemas."""

import json
from pathlib import Path
import tempfile
import unittest

from tools.bench_schema import (
    ChallengeSpec,
    append_jsonl,
    dump_json,
    load_challenge,
    read_jsonl,
    validate_arm,
    validate_trial_result,
)


def _valid_manifest(**overrides):
    data = {
        "id": "B01",
        "title": "Fix whitespace normalization",
        "category": "simple_fix",
        "language": "python",
        "timeout_seconds": 300,
        "prompt": "Fix the bug in ledger.py without altering unrelated files.",
        "setup_mode": "clean_commit",
        "visible_checks": ["python -m unittest discover -s tests"],
        "hidden_suite": "hidden/test_hidden.py",
        "allowed_paths": ["ledger.py", "tests/test_ledger.py"],
        "forbidden_paths": ["hidden/"],
        "preserved_files": ["README.md"],
    }
    data.update(overrides)
    return data


def _valid_trial_result(**overrides):
    data = {
        "execution_status": "completed",
        "scoring_status": "unscored",
        "check_status": None,
        "timeout_reason": None,
        "preservation_status": "clean",
        "discovery_mode": "implicit",
        "wall_seconds": 12.5,
        "turns": 4,
        "tokens": {"input": 1200, "output": 350},
        "commands_run": 3,
        "failed_commands": 1,
        "interventions": 0,
        "stop_events": [],
    }
    data.update(overrides)
    return data


class BenchSchemaTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="remora-bench-schema-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def _create_challenge(self, name="B01", manifest=None, create_workspace=True,
                          create_hidden=True, create_interrupted=False):
        challenge_dir = self.root / name
        challenge_dir.mkdir(parents=True, exist_ok=True)
        if manifest is not None:
            (challenge_dir / "challenge.json").write_bytes(
                (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
            )
        if create_workspace:
            (challenge_dir / "workspace").mkdir(exist_ok=True)
        if create_hidden and manifest and isinstance(manifest.get("hidden_suite"), str):
            hidden_path = challenge_dir / manifest["hidden_suite"]
            hidden_path.parent.mkdir(parents=True, exist_ok=True)
            hidden_path.write_bytes(b"import unittest\n")
        if create_interrupted:
            (challenge_dir / "interrupted").mkdir(exist_ok=True)
        return challenge_dir

    def test_load_challenge_valid_clean_commit_and_interrupted_state(self):
        clean_dir = self._create_challenge("B01", _valid_manifest())
        spec = load_challenge(clean_dir)
        self.assertIsInstance(spec, ChallengeSpec)
        self.assertEqual(spec.id, "B01")
        self.assertEqual(spec.setup_mode, "clean_commit")
        self.assertEqual(spec.visible_checks, ("python -m unittest discover -s tests",))
        self.assertEqual(spec.allowed_paths, ("ledger.py", "tests/test_ledger.py"))

        interrupted_dir = self._create_challenge(
            "B04",
            _valid_manifest(
                id="B04",
                category="interrupted_resume",
                setup_mode="interrupted_state",
            ),
            create_interrupted=True,
        )
        interrupted_spec = load_challenge(interrupted_dir)
        self.assertEqual(interrupted_spec.setup_mode, "interrupted_state")

    def test_load_challenge_rejects_missing_and_extra_keys(self):
        missing = _valid_manifest()
        del missing["prompt"]
        missing_dir = self._create_challenge("missing", missing)
        with self.assertRaisesRegex(ValueError, "missing keys"):
            load_challenge(missing_dir)

        extra = _valid_manifest(unexpected_flag=True)
        extra_dir = self._create_challenge("extra", extra)
        with self.assertRaisesRegex(ValueError, "unexpected keys"):
            load_challenge(extra_dir)

    def test_load_challenge_rejects_invalid_enums_language_and_timeout(self):
        bad_cases = [
            {"category": "unknown_category"},
            {"setup_mode": "dirty_branch"},
            {"language": "typescript"},
            {"timeout_seconds": 0},
            {"timeout_seconds": -5},
            {"timeout_seconds": True},
            {"timeout_seconds": False},
            {"timeout_seconds": 10.5},
        ]
        for index, overrides in enumerate(bad_cases):
            with self.subTest(overrides=overrides):
                challenge_dir = self._create_challenge(f"bad_{index}", _valid_manifest(**overrides))
                with self.assertRaises(ValueError):
                    load_challenge(challenge_dir)

    def test_load_challenge_rejects_unsafe_relative_paths(self):
        unsafe_paths = [
            "",
            "   ",
            "../secret.py",
            "sub/../../secret.py",
            "/etc/passwd",
            "C:/foo.py",
            "C:foo.py",
            "a\\b.py",
            "a//b.py",
        ]
        for field in ("hidden_suite", "allowed_paths", "forbidden_paths", "preserved_files"):
            for index, bad_path in enumerate(unsafe_paths):
                with self.subTest(field=field, bad_path=bad_path):
                    value = bad_path if field == "hidden_suite" else [bad_path]
                    challenge_dir = self._create_challenge(
                        f"path_{field}_{index}",
                        _valid_manifest(**{field: value}),
                        create_hidden=False,
                    )
                    with self.assertRaises(ValueError):
                        load_challenge(challenge_dir)

    def test_load_challenge_rejects_missing_required_directories_and_hidden_suite(self):
        no_ws = self._create_challenge("no_ws", _valid_manifest(), create_workspace=False)
        with self.assertRaisesRegex(ValueError, "workspace"):
            load_challenge(no_ws)

        no_hidden = self._create_challenge("no_hidden", _valid_manifest(), create_hidden=False)
        with self.assertRaisesRegex(ValueError, "hidden_suite"):
            load_challenge(no_hidden)

        no_interrupted = self._create_challenge(
            "no_interrupted",
            _valid_manifest(category="interrupted_resume", setup_mode="interrupted_state"),
            create_interrupted=False,
        )
        with self.assertRaisesRegex(ValueError, "interrupted"):
            load_challenge(no_interrupted)

    def test_load_challenge_rejects_symlink_escape_when_symlinks_available(self):
        outside = self.root / "outside"
        outside.mkdir()
        outside_test = outside / "test_escape.py"
        outside_test.write_bytes(b"import unittest\n")

        challenge_dir = self._create_challenge("symlink_hidden", _valid_manifest(), create_hidden=False)
        hidden_path = challenge_dir / "hidden" / "test_hidden.py"
        hidden_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            hidden_path.symlink_to(outside_test)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable in this environment")
        with self.assertRaisesRegex(ValueError, "link|reparse"):
            load_challenge(challenge_dir)

    def test_validate_arm(self):
        for arm in ("arm_a_raw", "arm_b_current", "arm_c_v020", "arm_c_skill-tuned_1"):
            self.assertEqual(validate_arm(arm), arm)
        for bad_arm in ("", "arm_b_v011", "arm_c_", "arm_c_UPPER", "arm_c_bad/slug", "arm_d_other", None):
            with self.subTest(bad_arm=bad_arm):
                with self.assertRaises(ValueError):
                    validate_arm(bad_arm)  # type: ignore[arg-type]

    def test_validate_trial_result_accepts_valid_unscored_and_scored_payloads(self):
        unscored = _valid_trial_result(turns=None, tokens=None)
        self.assertEqual(validate_trial_result(unscored), unscored)

        unscored_omitted_check = _valid_trial_result()
        del unscored_omitted_check["check_status"]
        self.assertEqual(validate_trial_result(unscored_omitted_check), unscored_omitted_check)

        scored = _valid_trial_result(
            scoring_status="scored",
            check_status="pass",
            arm="arm_c_v020",
            stop_events=[{"kind": "in_band", "detail": "Stopped at review gate"}],
        )
        self.assertEqual(validate_trial_result(scored), scored)

        command_timeout_scored = _valid_trial_result(
            execution_status="completed",
            scoring_status="scored",
            check_status="command_timeout",
            timeout_reason="command_timeout",
        )
        self.assertEqual(validate_trial_result(command_timeout_scored), command_timeout_scored)

        agent_timeout_unscored = _valid_trial_result(
            execution_status="agent_timeout",
            scoring_status="unscored",
            check_status=None,
            timeout_reason="agent_timeout",
        )
        self.assertEqual(validate_trial_result(agent_timeout_unscored), agent_timeout_unscored)

    def test_validate_trial_result_rejects_invalid_enums_and_telemetry(self):
        bad_payloads = [
            {"execution_status": "done"},
            {"scoring_status": "pending"},
            {"scoring_status": "scored", "check_status": None},
            {"scoring_status": "scored", "check_status": "passed"},
            {"scoring_status": "unscored", "check_status": "pass"},
            {"preservation_status": "dirty"},
            {"discovery_mode": "manual"},
            {"wall_seconds": -0.1},
            {"wall_seconds": True},
            {"wall_seconds": float("nan")},
            {"turns": -1},
            {"turns": True},
            {"tokens": {"input": -1}},
            {"tokens": {"input": True}},
            {"tokens": []},
            {"commands_run": -1},
            {"failed_commands": 4, "commands_run": 3},
            {"interventions": False},
            {"stop_events": [{"kind": "invalid", "detail": "bad"}]},
            {"stop_events": [{"kind": "dead_end", "detail": "   "}]},
            {"stop_events": ["not-a-dict"]},
            {"arm": "arm_d_invalid"},
        ]
        for overrides in bad_payloads:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    validate_trial_result(_valid_trial_result(**overrides))

    def test_validate_trial_result_rejects_timeout_consistency_errors(self):
        inconsistent = [
            {"execution_status": "agent_timeout", "timeout_reason": None},
            {"execution_status": "agent_timeout", "timeout_reason": "infra_timeout"},
            {"execution_status": "completed", "timeout_reason": "agent_timeout"},
            {
                "execution_status": "completed",
                "scoring_status": "scored",
                "check_status": "command_timeout",
                "timeout_reason": None,
            },
            {
                "execution_status": "completed",
                "scoring_status": "scored",
                "check_status": "pass",
                "timeout_reason": "command_timeout",
            },
            {"execution_status": "completed", "timeout_reason": "infra_timeout"},
        ]
        for overrides in inconsistent:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValueError):
                    validate_trial_result(_valid_trial_result(**overrides))

    def test_json_and_jsonl_helpers_use_lf_and_round_trip(self):
        json_path = self.root / "out" / "result.json"
        payload = _valid_trial_result()
        dump_json(json_path, payload)
        raw_bytes = json_path.read_bytes()
        self.assertNotIn(b"\r\n", raw_bytes)
        self.assertEqual(json.loads(raw_bytes.decode("utf-8")), payload)

        jsonl_path = self.root / "out" / "results.jsonl"
        append_jsonl(jsonl_path, {"id": "t1"})
        append_jsonl(jsonl_path, {"id": "t2"})
        self.assertNotIn(b"\r\n", jsonl_path.read_bytes())
        self.assertEqual(read_jsonl(jsonl_path), [{"id": "t1"}, {"id": "t2"}])

        dup_path = self.root / "out" / "dup.jsonl"
        dup_path.write_bytes(b'{"id": "a", "id": "b"}\n')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_jsonl(dup_path)


if __name__ == "__main__":
    unittest.main()
