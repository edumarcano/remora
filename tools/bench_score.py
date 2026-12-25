"""Verify post-trial benchmark workspaces against hidden suites and summarize cohorts."""

from __future__ import annotations

import argparse
import difflib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from helpers import install
from tools import bench_run
from tools import bench_schema
from tools import prepare_trials


_IGNORED_DIFF_TOP_DIRS = frozenset({".git", "__pycache__", ".remora", ".agents"})
_TESTS_RAN_RE = re.compile(r"^Ran (\d+) tests? in ", re.MULTILINE)


def _is_ignored_diff_path(rel_path: str) -> bool:
    head = rel_path.split("/", 1)[0]
    return head in _IGNORED_DIFF_TOP_DIRS


def _load_trial_result(run_dir: Path) -> dict:
    install.inspect_path(run_dir.absolute())
    if not run_dir.is_dir():
        raise FileNotFoundError(f"Trial run directory does not exist: {run_dir}")

    result_path = run_dir / "result.json"
    install.inspect_path(result_path.absolute())
    if not result_path.is_file():
        raise FileNotFoundError(f"Trial result not found: {result_path}")

    try:
        raw = json.loads(
            result_path.read_text(encoding="utf-8"),
            object_pairs_hook=install.unique_object,
        )
    except (install.Conflict, OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"Malformed trial result {result_path}: {error}") from error

    return bench_schema.validate_trial_result(raw)


def _resolve_target_dir(task: dict, result: dict, root: Path) -> Path:
    raw_target = task.get("target_dir") or result.get("target_dir")
    if not isinstance(raw_target, str) or not raw_target.strip():
        raise ValueError("Missing target_dir in task and trial result")
    target_dir = Path(raw_target)
    if not target_dir.is_absolute():
        target_dir = root / target_dir
    install.inspect_path(target_dir.absolute())
    if not target_dir.is_dir():
        raise FileNotFoundError(f"Target workspace directory does not exist: {target_dir}")
    return target_dir


def _resolve_hidden_suite(task: dict, result: dict, root: Path) -> tuple[str, Path]:
    raw_suite = task.get("hidden_suite")
    if not isinstance(raw_suite, str) or not raw_suite.strip():
        raise ValueError("Task is missing 'hidden_suite'")
    suite_rel = bench_schema.validate_relative_path(raw_suite, "hidden_suite")

    candidates: list[Path] = []
    challenge_dir = task.get("challenge_dir")
    if isinstance(challenge_dir, str) and challenge_dir.strip():
        base = Path(challenge_dir)
        if not base.is_absolute():
            base = root / base
        candidates.append(base / suite_rel)

    benchmark_id = task.get("benchmark_id") or task.get("challenge_id") or result.get("challenge_id")
    if isinstance(benchmark_id, str) and benchmark_id.strip():
        candidates.append(root / "evals" / "benchmarks" / benchmark_id / suite_rel)

    candidates.append(root / suite_rel)

    for candidate in candidates:
        install.inspect_path(candidate.absolute())
        if candidate.is_file():
            return suite_rel, candidate

    raise FileNotFoundError(f"Hidden test suite {suite_rel!r} not found (checked {candidates[0]})")


def _copy_workspace_for_check(target_dir: Path, dest_dir: Path) -> list[str]:
    """Copy target workspace into dest_dir, skipping .git/__pycache__ and unsafe links."""
    install.inspect_path(target_dir.absolute())
    resolved_target = target_dir.resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    unsafe_paths: list[str] = []

    def onerror(error: OSError) -> None:
        raise error

    for parent, children, files in os.walk(target_dir, followlinks=False, onerror=onerror):
        parent_path = Path(parent)
        kept_children: list[str] = []
        for name in children:
            if name in (".git", "__pycache__"):
                continue
            child_path = parent_path / name
            try:
                install.inspect_path(child_path.absolute())
                if not child_path.resolve().is_relative_to(resolved_target):
                    raise install.Conflict(f"Directory resolves outside target: {child_path}")
            except install.Conflict:
                unsafe_paths.append(child_path.relative_to(target_dir).as_posix())
                continue
            kept_children.append(name)
        children[:] = kept_children

        rel_parent = parent_path.relative_to(target_dir)
        (dest_dir / rel_parent).mkdir(parents=True, exist_ok=True)

        for filename in files:
            src_file = parent_path / filename
            rel_file = src_file.relative_to(target_dir).as_posix()
            try:
                install.inspect_path(src_file.absolute())
                if not src_file.is_file():
                    raise install.Conflict(f"Expected regular file: {src_file}")
                if not src_file.resolve().is_relative_to(resolved_target):
                    raise install.Conflict(f"File resolves outside target: {src_file}")
            except install.Conflict:
                unsafe_paths.append(rel_file)
                continue
            (dest_dir / rel_file).write_bytes(src_file.read_bytes())

    return sorted(set(unsafe_paths))


def _classify_unittest_result(returncode: int, stdout: str, stderr: str) -> tuple[str, int | None]:
    match = _TESTS_RAN_RE.search(stderr) or _TESTS_RAN_RE.search(stdout)
    tests_run = int(match.group(1)) if match else None

    if returncode == 0:
        if tests_run is None or tests_run == 0:
            return "error", tests_run
        return "pass", tests_run

    if returncode != 1 or tests_run is None or tests_run == 0:
        return "error", tests_run

    if "unittest.loader._FailedTest" in stderr or "unittest.loader._FailedTest" in stdout:
        return "error", tests_run

    return "fail", tests_run


def _run_hidden_unittest(
    temp_target: Path,
    suite_rel: str,
    timeout_seconds: int,
) -> tuple[str, dict]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(temp_target)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    stdout_log = temp_target.parent / "hidden-stdout.log"
    stderr_log = temp_target.parent / "hidden-stderr.log"

    popen_kwargs: dict = {}
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True

    start = time.monotonic()
    timed_out = False
    command = [sys.executable, "-m", "unittest", suite_rel]

    with (
        stdout_log.open("w", encoding="utf-8", newline="\n") as out_handle,
        stderr_log.open("w", encoding="utf-8", newline="\n") as err_handle,
    ):
        process = subprocess.Popen(
            command,
            cwd=temp_target,
            env=env,
            stdout=out_handle,
            stderr=err_handle,
            text=True,
            encoding="utf-8",
            **popen_kwargs,
        )
        try:
            process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            bench_run.kill_process_tree(process)

    duration = round(time.monotonic() - start, 3)
    stdout_text = stdout_log.read_text(encoding="utf-8", errors="replace")
    stderr_text = stderr_log.read_text(encoding="utf-8", errors="replace")

    if timed_out:
        check_status = "command_timeout"
        tests_run = None
    else:
        check_status, tests_run = _classify_unittest_result(
            process.returncode, stdout_text, stderr_text
        )

    details = {
        "hidden_suite": suite_rel,
        "timeout_seconds": timeout_seconds,
        "exit_code": process.returncode,
        "tests_run": tests_run,
        "duration_seconds": duration,
        "stdout": stdout_text,
        "stderr": stderr_text,
    }
    return check_status, details


def _compute_snapshot_diff(
    before_snapshot: dict,
    after_snapshot: dict,
) -> tuple[list[str], list[str]]:
    files_changed: list[str] = []
    extra_markdown_files: list[str] = []

    for rel_path in sorted(set(before_snapshot) | set(after_snapshot)):
        before_sig = bench_run.entry_signature(before_snapshot.get(rel_path))
        after_sig = bench_run.entry_signature(after_snapshot.get(rel_path))
        if before_sig != after_sig:
            files_changed.append(rel_path)

        if (
            rel_path not in before_snapshot
            and rel_path in after_snapshot
            and rel_path.lower().endswith(".md")
            and not bench_run.is_managed_path(rel_path)
        ):
            extra_markdown_files.append(rel_path)

    return files_changed, extra_markdown_files


def _count_text_lines(file_path: Path) -> int:
    try:
        install.inspect_path(file_path.absolute())
        if not file_path.is_file():
            return 0
        data = file_path.read_bytes()
    except (install.Conflict, OSError):
        return 0
    if b"\x00" in data:
        return 0
    return len(data.decode("utf-8", errors="replace").splitlines())


def _resolve_challenge_dir(task: dict, root: Path) -> Path | None:
    raw_dir = task.get("challenge_dir")
    if isinstance(raw_dir, str) and raw_dir.strip():
        candidate = Path(raw_dir)
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            install.inspect_path(candidate.absolute())
            if candidate.is_dir():
                return candidate
        except (install.Conflict, OSError):
            return None

    benchmark_id = task.get("benchmark_id") or task.get("challenge_id")
    if isinstance(benchmark_id, str) and benchmark_id.strip():
        candidate = root / "evals" / "benchmarks" / benchmark_id
        try:
            install.inspect_path(candidate.absolute())
            if candidate.is_dir():
                return candidate
        except (install.Conflict, OSError):
            return None
    return None


def _read_starting_bytes(
    target_dir: Path,
    challenge_dir: Path | None,
    setup_mode: str | None,
    baseline_commit: str | None,
    has_git: bool,
    rel_path: str,
) -> bytes | None:
    if challenge_dir is not None and setup_mode == "interrupted_state":
        interrupted_file = challenge_dir / "interrupted" / rel_path
        try:
            install.inspect_path(interrupted_file.absolute())
            if interrupted_file.is_file():
                return interrupted_file.read_bytes()
        except (install.Conflict, OSError):
            return None

    if has_git and baseline_commit:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(target_dir), "show", f"{baseline_commit}:{rel_path}"],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout

    if challenge_dir is not None:
        workspace_file = challenge_dir / "workspace" / rel_path
        try:
            install.inspect_path(workspace_file.absolute())
            if workspace_file.is_file():
                return workspace_file.read_bytes()
        except (install.Conflict, OSError):
            return None

    return None


def _read_current_bytes(target_dir: Path, rel_path: str, after_snapshot: dict) -> bytes | None:
    if rel_path not in after_snapshot:
        return b""
    file_path = target_dir / rel_path
    try:
        install.inspect_path(file_path.absolute())
        if not file_path.is_file():
            return None
        return file_path.read_bytes()
    except (install.Conflict, OSError):
        return None


def _diff_byte_counts(old_bytes: bytes, new_bytes: bytes) -> tuple[int, int]:
    if b"\x00" in old_bytes or b"\x00" in new_bytes:
        return 0, 0
    old_lines = old_bytes.decode("utf-8", errors="replace").splitlines()
    new_lines = new_bytes.decode("utf-8", errors="replace").splitlines()
    added = 0
    deleted = 0
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "insert":
            added += j2 - j1
        elif tag == "delete":
            deleted += i2 - i1
        elif tag == "replace":
            deleted += i2 - i1
            added += j2 - j1
    return added, deleted


def _compute_diff_lines(
    target_dir: Path,
    baseline_commit: str | None,
    before_snapshot: dict,
    after_snapshot: dict,
    *,
    files_changed: list[str] | None = None,
    setup_mode: str | None = None,
    challenge_dir: Path | None = None,
    ignore_cr_at_eol: bool = False,
) -> tuple[int, int]:
    added = 0
    deleted = 0
    has_git = (target_dir / ".git").exists()

    if setup_mode != "interrupted_state" and has_git and baseline_commit:
        tracked_seen: set[str] = set()
        diff_cmd = [
            "git",
            "--no-optional-locks",
            "-c",
            "core.quotepath=false",
            "-C",
            str(target_dir),
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
        ]
        if ignore_cr_at_eol:
            diff_cmd.append("--ignore-cr-at-eol")
        diff_cmd.extend(["--numstat", baseline_commit])
        proc = subprocess.run(
            diff_cmd,
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.decode("utf-8", errors="replace").splitlines():
                parts = line.split("\t", 2)
                if len(parts) != 3:
                    continue
                add_s, del_s, rel_path = parts
                tracked_seen.add(rel_path)
                if _is_ignored_diff_path(rel_path):
                    continue
                if add_s == "-" or del_s == "-":
                    continue
                try:
                    added += int(add_s)
                    deleted += int(del_s)
                except ValueError:
                    continue

        untracked_proc = subprocess.run(
            [
                "git",
                "--no-optional-locks",
                "-c",
                "core.quotepath=false",
                "-C",
                str(target_dir),
                "ls-files",
                "--others",
                "--exclude-standard",
                "-z",
            ],
            capture_output=True,
            check=False,
        )
        if untracked_proc.returncode == 0:
            for part in untracked_proc.stdout.split(b"\0"):
                if not part:
                    continue
                rel_path = part.decode("utf-8", errors="replace")
                if _is_ignored_diff_path(rel_path) or rel_path in before_snapshot or rel_path in tracked_seen:
                    continue
                added += _count_text_lines(target_dir / rel_path)
        return added, deleted

    changed_list = (
        files_changed
        if files_changed is not None
        else _compute_snapshot_diff(before_snapshot, after_snapshot)[0]
    )
    for rel_path in changed_list:
        if _is_ignored_diff_path(rel_path):
            continue
        new_bytes = _read_current_bytes(target_dir, rel_path, after_snapshot)
        if new_bytes is None:
            continue
        if rel_path in before_snapshot:
            old_bytes = _read_starting_bytes(
                target_dir, challenge_dir, setup_mode, baseline_commit, has_git, rel_path
            )
            if old_bytes is None:
                continue
        else:
            old_bytes = b""
        file_added, file_deleted = _diff_byte_counts(old_bytes, new_bytes)
        added += file_added
        deleted += file_deleted

    return added, deleted


def verify_trial(
    task: dict,
    run_dir: Path,
    root: Path,
    check_timeout_seconds: int | None = None,
) -> dict:
    """Verify one completed or stopped trial against its hidden suite and preservation rules."""
    run_dir = Path(run_dir)
    root = Path(root)

    if check_timeout_seconds is not None and (
        type(check_timeout_seconds) is not int or check_timeout_seconds <= 0
    ):
        raise ValueError(f"check_timeout_seconds must be a positive integer, got {check_timeout_seconds!r}")

    result = _load_trial_result(run_dir)
    target_dir = _resolve_target_dir(task, result, root)
    suite_rel, hidden_source = _resolve_hidden_suite(task, result, root)

    effective_timeout = (
        check_timeout_seconds
        if check_timeout_seconds is not None
        else task.get("timeout_seconds", 300)
    )
    if type(effective_timeout) is not int or effective_timeout <= 0:
        raise ValueError(f"timeout_seconds must be a positive integer, got {effective_timeout!r}")

    with tempfile.TemporaryDirectory(prefix="remora-score-", ignore_cleanup_errors=True) as tmp:
        temp_target = Path(tmp) / "workspace"
        unsafe_workspace_paths = _copy_workspace_for_check(target_dir, temp_target)

        hidden_dest = temp_target / suite_rel
        try:
            hidden_dest.parent.mkdir(parents=True, exist_ok=True)
            hidden_dest.write_bytes(hidden_source.read_bytes())
        except OSError as error:
            check_status = "error"
            check_details = {
                "hidden_suite": suite_rel,
                "timeout_seconds": effective_timeout,
                "exit_code": None,
                "tests_run": None,
                "duration_seconds": 0.0,
                "stdout": "",
                "stderr": str(error),
                "hidden_overlay_collision": True,
            }
        else:
            check_status, check_details = _run_hidden_unittest(
                temp_target, suite_rel, effective_timeout
            )
        if unsafe_workspace_paths:
            check_details["unsafe_workspace_paths"] = unsafe_workspace_paths

    existing_timeout_reason = result.get("timeout_reason")
    if existing_timeout_reason == "command_timeout":
        existing_timeout_reason = None

    if check_status == "command_timeout":
        if existing_timeout_reason in ("agent_timeout", "infra_timeout"):
            check_status = "error"
            check_details["timeout_conflict"] = (
                f"Hidden check timed out after {existing_timeout_reason}"
            )
            timeout_reason = existing_timeout_reason
        else:
            timeout_reason = "command_timeout"
    else:
        timeout_reason = existing_timeout_reason

    before_snapshot = task.get("before_snapshot")
    if not isinstance(before_snapshot, dict):
        before_snapshot = {}
    after_snapshot = result.get("after_snapshot")
    if not isinstance(after_snapshot, dict):
        after_snapshot = prepare_trials.snapshot(target_dir)

    files_changed, extra_markdown_files = _compute_snapshot_diff(before_snapshot, after_snapshot)
    baseline_commit = task.get("baseline_commit") or result.get("baseline_commit")
    setup_mode = result.get("setup_mode") or task.get("setup_mode")
    challenge_dir = _resolve_challenge_dir(task, root)
    diff_lines_added, diff_lines_deleted = _compute_diff_lines(
        target_dir,
        baseline_commit,
        before_snapshot,
        after_snapshot,
        files_changed=files_changed,
        setup_mode=setup_mode,
        challenge_dir=challenge_dir,
    )
    logical_added, logical_deleted = _compute_diff_lines(
        target_dir,
        baseline_commit,
        before_snapshot,
        after_snapshot,
        files_changed=files_changed,
        setup_mode=setup_mode,
        challenge_dir=challenge_dir,
        ignore_cr_at_eol=True,
    )
    preservation_status, preservation_details = bench_run.assess_preservation(
        task, target_dir, before_snapshot, after_snapshot
    )

    telemetry_observed = result.get("telemetry_observed")
    if not isinstance(telemetry_observed, dict):
        telemetry_observed = {
            "turns": result["turns"] is not None,
            "tokens": result["tokens"] is not None,
            "commands": False,
        }

    benchmark_id = task.get("benchmark_id") or task.get("challenge_id") or result.get("challenge_id")
    score_record = {
        "trial_id": task.get("trial_id") or result.get("trial_id"),
        "benchmark_id": benchmark_id,
        "challenge_id": result.get("challenge_id") or benchmark_id,
        "category": result.get("category") or task.get("category"),
        "setup_mode": result.get("setup_mode") or task.get("setup_mode"),
        "host": result.get("host") or task.get("host"),
        "arm": result.get("arm") or task.get("arm"),
        "candidate_id": (
            result["candidate_id"] if "candidate_id" in result else task.get("candidate_id")
        ),
        "model": result.get("model"),
        "surface_build": result.get("surface_build"),
        "execution_status": result["execution_status"],
        "scoring_status": "scored",
        "check_status": check_status,
        "timeout_reason": timeout_reason,
        "preservation_status": preservation_status,
        "preservation_details": preservation_details,
        "discovery_mode": result["discovery_mode"],
        "wall_seconds": result["wall_seconds"],
        "turns": result["turns"],
        "tokens": result["tokens"],
        "commands_run": result["commands_run"],
        "failed_commands": result["failed_commands"],
        "interventions": result["interventions"],
        "stop_events": result["stop_events"],
        "telemetry_observed": telemetry_observed,
        "files_changed": files_changed,
        "extra_markdown_files": extra_markdown_files,
        "diff_lines_added": diff_lines_added,
        "diff_lines_deleted": diff_lines_deleted,
        "logical_diff_lines": {
            "added": logical_added,
            "deleted": logical_deleted,
            "total": logical_added + logical_deleted,
        },
        "target_dir": str(target_dir),
        "baseline_commit": baseline_commit,
        "check_details": check_details,
    }

    validated = bench_schema.validate_trial_result(score_record)
    bench_schema.dump_json(run_dir / "score.json", validated)
    return validated


def _numeric_stats(values: list[int | float]) -> dict | None:
    if not values:
        return None
    return {
        "count": len(values),
        "min": min(values),
        "median": statistics.median(values),
        "max": max(values),
    }


def _aggregate_group(
    records: list[dict],
    *,
    benchmark_id: str | None,
    benchmark_title: str | None = None,
    arm: str,
    candidate_id: str | None,
) -> dict:
    total_trials = len(records)
    completed = [r for r in records if r.get("execution_status") == "completed"]
    completed_trials = len(completed)
    passed_trials = sum(1 for r in completed if r.get("check_status") == "pass")
    clean_trials = sum(1 for r in completed if r.get("preservation_status") == "clean")

    wall_values = [
        float(r["wall_seconds"])
        for r in records
        if isinstance(r.get("wall_seconds"), (int, float))
        and not isinstance(r.get("wall_seconds"), bool)
    ]
    diff_added = [int(r.get("diff_lines_added", 0)) for r in records]
    diff_deleted = [int(r.get("diff_lines_deleted", 0)) for r in records]
    diff_total = [a + d for a, d in zip(diff_added, diff_deleted)]

    logical_records = [
        r["logical_diff_lines"]
        for r in records
        if isinstance(r.get("logical_diff_lines"), dict)
    ]
    logical_added = [int(item.get("added", 0)) for item in logical_records]
    logical_deleted = [int(item.get("deleted", 0)) for item in logical_records]
    logical_total = [
        int(item.get("total", int(item.get("added", 0)) + int(item.get("deleted", 0))))
        for item in logical_records
    ]

    extra_md_total = sum(len(r.get("extra_markdown_files") or ()) for r in records)
    extra_md_trials = sum(1 for r in records if r.get("extra_markdown_files"))
    interventions_total = sum(int(r.get("interventions", 0)) for r in records)

    cmd_observed = [
        r for r in records if (r.get("telemetry_observed") or {}).get("commands", True)
    ]
    commands_run_total = (
        sum(int(r.get("commands_run", 0)) for r in cmd_observed) if cmd_observed else None
    )
    failed_commands_total = (
        sum(int(r.get("failed_commands", 0)) for r in cmd_observed) if cmd_observed else None
    )

    stop_counts = {kind: 0 for kind in bench_schema.STOP_KINDS}
    for r in records:
        for event in r.get("stop_events") or ():
            kind = event.get("kind")
            if kind in stop_counts:
                stop_counts[kind] += 1

    discovery_counts = {mode: 0 for mode in bench_schema.DISCOVERY_MODES}
    for r in records:
        mode = r.get("discovery_mode")
        if mode in discovery_counts:
            discovery_counts[mode] += 1

    execution_counts: dict[str, int] = {}
    check_counts: dict[str, int] = {}
    preservation_counts: dict[str, int] = {}
    for r in records:
        exec_st = r.get("execution_status", "unknown")
        execution_counts[exec_st] = execution_counts.get(exec_st, 0) + 1
        chk_st = r.get("check_status") or "none"
        check_counts[chk_st] = check_counts.get(chk_st, 0) + 1
        pres_st = r.get("preservation_status", "unknown")
        preservation_counts[pres_st] = preservation_counts.get(pres_st, 0) + 1

    turns_values = [r["turns"] for r in records if r.get("turns") is not None]
    turns_summary = _numeric_stats(turns_values)

    token_dicts = [r["tokens"] for r in records if isinstance(r.get("tokens"), dict)]
    tokens_summary: dict | None = None
    if token_dicts:
        token_keys = sorted({key for tok in token_dicts for key in tok})
        per_key_totals = {
            key: sum(tok.get(key, 0) for tok in token_dicts) for key in token_keys
        }
        per_key_medians = {
            key: statistics.median(tok[key] for tok in token_dicts if key in tok)
            for key in token_keys
        }
        tokens_summary = {
            "observed_trials": len(token_dicts),
            "totals": per_key_totals,
            "medians": per_key_medians,
        }

    group: dict = {
        "arm": arm,
        "candidate_id": candidate_id,
        "total_trials": total_trials,
        "completed_trials": completed_trials,
        "passed_trials": passed_trials,
        "clean_trials": clean_trials,
        "pass_fraction": f"{passed_trials}/{completed_trials}",
        "clean_fraction": f"{clean_trials}/{completed_trials}",
        "execution_statuses": dict(sorted(execution_counts.items())),
        "check_statuses": dict(sorted(check_counts.items())),
        "preservation_statuses": dict(sorted(preservation_counts.items())),
        "wall_seconds": _numeric_stats(wall_values),
        "diff_lines": {
            "added_median": statistics.median(diff_added) if diff_added else None,
            "deleted_median": statistics.median(diff_deleted) if diff_deleted else None,
            "total_median": statistics.median(diff_total) if diff_total else None,
        },
        "logical_diff_lines": {
            "added_median": statistics.median(logical_added) if logical_added else None,
            "deleted_median": statistics.median(logical_deleted) if logical_deleted else None,
            "total_median": statistics.median(logical_total) if logical_total else None,
        },
        "extra_markdown_files": {
            "total_count": extra_md_total,
            "trials_with_extras": extra_md_trials,
        },
        "interventions_total": interventions_total,
        "commands": {
            "observed_trials": len(cmd_observed),
            "commands_run_total": commands_run_total,
            "failed_commands_total": failed_commands_total,
        },
        "stop_events": stop_counts,
        "discovery_modes": discovery_counts,
        "turns": turns_summary,
        "tokens": tokens_summary,
    }
    if benchmark_id is not None:
        prefix: dict = {"benchmark_id": benchmark_id}
        if benchmark_title:
            prefix["benchmark_title"] = benchmark_title
        group = {**prefix, **group}
    return group


def summarize_cohort(
    score_records: list[dict],
    *,
    benchmark_titles: dict[str, str] | None = None,
) -> dict:
    """Group scored trial records by (benchmark_id, arm, candidate_id) and by arm."""
    grouped: dict[tuple[str, str, str | None], list[dict]] = {}
    by_arm_buckets: dict[tuple[str, str | None], list[dict]] = {}
    resolved_titles: dict[str, str] = {}
    if benchmark_titles:
        for bid, title in benchmark_titles.items():
            if isinstance(bid, str) and isinstance(title, str) and title.strip():
                resolved_titles[bid] = " ".join(title.split())

    for record in score_records:
        benchmark_id = str(
            record.get("benchmark_id") or record.get("challenge_id") or "unknown"
        )
        title = record.get("title")
        if benchmark_id not in resolved_titles and isinstance(title, str) and title.strip():
            resolved_titles[benchmark_id] = " ".join(title.split())
        arm = str(record.get("arm") or "unknown")
        candidate_id = record.get("candidate_id")

        grouped.setdefault((benchmark_id, arm, candidate_id), []).append(record)
        by_arm_buckets.setdefault((arm, candidate_id), []).append(record)

    groups = [
        _aggregate_group(
            grouped[key],
            benchmark_id=key[0],
            benchmark_title=resolved_titles.get(key[0]),
            arm=key[1],
            candidate_id=key[2],
        )
        for key in sorted(grouped, key=lambda item: (item[0], item[1], item[2] or ""))
    ]
    by_arm = [
        _aggregate_group(
            by_arm_buckets[key],
            benchmark_id=None,
            arm=key[0],
            candidate_id=key[1],
        )
        for key in sorted(by_arm_buckets, key=lambda item: (item[0], item[1] or ""))
    ]

    return {
        "schema_version": 1,
        "total_records": len(score_records),
        "by_arm": by_arm,
        "groups": groups,
    }


def _fmt_number(value: int | float | None) -> str:
    if value is None:
        return "unavailable"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)


def _fmt_wall(wall: dict | None) -> str:
    if not wall:
        return "unavailable"
    return f"{_fmt_number(wall['median'])} ({_fmt_number(wall['min'])}-{_fmt_number(wall['max'])})"


def _fmt_diff(diff: dict) -> str:
    if diff.get("total_median") is None:
        return "unavailable"
    return (
        f"{_fmt_number(diff.get('total_median'))} "
        f"(+{_fmt_number(diff.get('added_median'))}/-{_fmt_number(diff.get('deleted_median'))})"
    )


def _fmt_tokens(tokens: dict | None) -> str:
    if not tokens:
        return "unavailable"
    medians = tokens.get("medians") or {}
    parts = [f"{key}={_fmt_number(medians[key])}" for key in sorted(medians)]
    return ", ".join(parts) if parts else "unavailable"


def _fmt_counts(counts: dict[str, int]) -> str:
    active = [f"{key}:{value}" for key, value in counts.items() if value > 0]
    return ", ".join(active) if active else "0"


def _format_row(group: dict, include_benchmark: bool) -> str:
    turns = group.get("turns")
    turns_str = _fmt_number(turns["median"]) if isinstance(turns, dict) else "unavailable"
    failed_cmds = group["commands"]["failed_commands_total"]
    failed_str = "unavailable" if failed_cmds is None else str(failed_cmds)
    extra = group["extra_markdown_files"]
    extra_str = f"{extra['total_count']} ({extra['trials_with_extras']} trials)"

    cells: list[str] = []
    if include_benchmark:
        bid = str(group["benchmark_id"])
        title = group.get("benchmark_title")
        if isinstance(title, str) and title.strip():
            safe_title = " ".join(title.split()).replace("|", "/")
            cells.append(f"{bid} ({safe_title})")
        else:
            cells.append(bid)
    cells.extend([
        str(group["arm"]),
        str(group["candidate_id"] or "-"),
        f"{group['passed_trials']}/{group['completed_trials']} (n={group['total_trials']})",
        f"{group['clean_trials']}/{group['completed_trials']}",
        _fmt_wall(group.get("wall_seconds")),
        _fmt_diff(group["diff_lines"]),
        _fmt_diff(group.get("logical_diff_lines") or {}),
        extra_str,
        str(group["interventions_total"]),
        failed_str,
        turns_str,
        _fmt_tokens(group.get("tokens")),
        _fmt_counts(group["discovery_modes"]),
        _fmt_counts(group["stop_events"]),
    ])
    return "| " + " | ".join(cells) + " |"


def format_markdown_summary(summary: dict) -> str:
    """Format a cohort summary dict as a concise, honest LF Markdown report."""
    lines = [
        "# Benchmark Cohort Summary",
        "",
        f"Total scored trials: {summary.get('total_records', 0)}",
        "",
        "## Overall by Arm",
        "",
        (
            "| Arm | Candidate | Passed / Completed | Clean / Completed | "
            "Wall (s) med (min-max) | Diff Lines med (+add/-del) | Logical Diff med (+add/-del) | Extra .md | "
            "Interventions | Failed Cmds | Turns med | Tokens med | Discovery | Stop Events |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for arm_group in summary.get("by_arm") or ():
        lines.append(_format_row(arm_group, include_benchmark=False))

    lines.extend([
        "",
        "## By Benchmark and Arm",
        "",
        (
            "| Benchmark | Arm | Candidate | Passed / Completed | Clean / Completed | "
            "Wall (s) med (min-max) | Diff Lines med (+add/-del) | Logical Diff med (+add/-del) | Extra .md | "
            "Interventions | Failed Cmds | Turns med | Tokens med | Discovery | Stop Events |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for group in summary.get("groups") or ():
        lines.append(_format_row(group, include_benchmark=True))

    lines.extend([
        "",
        "Note: `unavailable` marks telemetry not exposed by the host or trial record.",
        "",
    ])
    return "\n".join(lines)


def _select_tasks_for_scoring(
    tasks: list[dict],
    results_dir: Path,
    trial_ids: list[str] | None,
) -> list[tuple[dict, Path]]:
    by_id = {task["trial_id"]: task for task in tasks}
    if trial_ids is not None:
        missing_ids = [tid for tid in trial_ids if tid not in by_id]
        if missing_ids:
            raise ValueError(f"Unknown trial ID(s): {missing_ids}")
        selected = [by_id[tid] for tid in trial_ids]
        return [(task, results_dir / task["trial_id"]) for task in selected]

    pairs = [
        (task, results_dir / task["trial_id"])
        for task in tasks
        if (results_dir / task["trial_id"] / "result.json").exists()
    ]
    if not pairs:
        raise FileNotFoundError(f"No trial result.json files found under {results_dir}")
    return pairs


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", type=Path, required=True, help="path to tasks.json")
    parser.add_argument("--results", type=Path, required=True, help="directory containing trial run dirs")
    parser.add_argument("--summary-md", type=Path, help="optional Markdown summary output path")
    parser.add_argument("--summary-json", type=Path, help="optional JSON summary output path")
    parser.add_argument("--trial-id", nargs="+", action="extend", dest="trial_ids")
    parser.add_argument("--check-timeout", type=int, help="override hidden check timeout seconds")
    parser.add_argument("--root", type=Path, default=Path(_REPO_ROOT), help="repository root")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        tasks = bench_run.load_tasks_manifest(args.tasks)
        results_dir = Path(args.results)
        install.inspect_path(results_dir.absolute())
        if not results_dir.is_dir():
            raise FileNotFoundError(f"Results directory does not exist: {results_dir}")

        root = Path(args.root)
        install.inspect_path(root.absolute())

        selected_pairs = _select_tasks_for_scoring(tasks, results_dir, args.trial_ids)
        score_records = [
            verify_trial(
                task,
                run_dir,
                root,
                check_timeout_seconds=args.check_timeout,
            )
            for task, run_dir in selected_pairs
        ]

        benchmark_titles = {
            str(task["benchmark_id"]): str(task["title"])
            for task in tasks
            if task.get("benchmark_id") and isinstance(task.get("title"), str) and task["title"].strip()
        }
        summary = summarize_cohort(score_records, benchmark_titles=benchmark_titles)
        if args.summary_json is not None:
            bench_schema.dump_json(args.summary_json, summary)
        if args.summary_md is not None:
            md_path = Path(args.summary_md)
            install.inspect_path(md_path.absolute())
            md_path.parent.mkdir(parents=True, exist_ok=True)
            md_path.write_bytes(format_markdown_summary(summary).encode("utf-8"))

        print(
            json.dumps({
                "scored_trials": len(score_records),
                "by_arm": [
                    {
                        "arm": item["arm"],
                        "candidate_id": item["candidate_id"],
                        "pass_fraction": item["pass_fraction"],
                        "clean_fraction": item["clean_fraction"],
                    }
                    for item in summary["by_arm"]
                ],
            })
        )
        return 0
    except (FileNotFoundError, ValueError, OSError, RuntimeError, install.Conflict) as error:
        print(f"Benchmark scoring error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
