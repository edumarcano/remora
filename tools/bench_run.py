"""Run automated Codex benchmark trials and collect manual Antigravity trial records."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from typing import Protocol

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from helpers import install
from tools import bench_schema
from tools import prepare_trials


DEFAULT_ANTIGRAVITY_SKILLS_DIR = Path.home() / ".gemini" / "config" / "skills"
DEFAULT_AGY_CLI_PERSONAL_SKILL_DIRS = (
    Path.home() / ".gemini" / "antigravity-cli" / "skills",
    Path.home() / ".gemini" / "skills",
    Path.home() / ".agents" / "skills",
)
DEFAULT_CODEX_SKILLS_DIR = Path.home() / ".agents" / "skills"
_MANAGED_TOP_DIRS = frozenset({".remora", ".agents"})

_TOKEN_KEY_MAP = {
    "input": "input",
    "input_tokens": "input",
    "output": "output",
    "output_tokens": "output",
    "cached_input": "cached_input",
    "cached_input_tokens": "cached_input",
    "cache_read_tokens": "cached_input",
    "reasoning_output": "reasoning_output",
    "reasoning_output_tokens": "reasoning_output",
    "thinking_tokens": "reasoning_output",
    "total": "total",
    "total_tokens": "total",
}


class AgentAdapter(Protocol):
    """Protocol implemented by benchmark trial runners."""

    def run_trial(self, task: dict, run_dir: Path, timeout_seconds: int) -> dict:
        ...


def load_tasks_manifest(tasks_path: Path) -> list[dict]:
    """Load task entries from a tasks.json file (supports manifest object or list)."""
    tasks_path = Path(tasks_path)
    install.inspect_path(tasks_path.absolute())
    if not tasks_path.is_file():
        raise FileNotFoundError(f"Tasks manifest not found: {tasks_path}")
    try:
        raw = json.loads(
            tasks_path.read_text(encoding="utf-8"),
            object_pairs_hook=install.unique_object,
        )
    except (install.Conflict, OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"Malformed tasks.json: {error}") from error

    if isinstance(raw, dict):
        tasks = raw.get("tasks")
    elif isinstance(raw, list):
        tasks = raw
    else:
        raise ValueError("tasks.json must be a JSON object with 'tasks' or a list of tasks")

    if not isinstance(tasks, list) or not all(isinstance(item, dict) for item in tasks):
        raise ValueError("tasks.json 'tasks' entry must be a list of task objects")
    return tasks


def _git_output(target_dir: Path, *args: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(target_dir), *args],
        capture_output=True,
        check=False,
    )
    return proc.returncode, proc.stdout.decode("utf-8", errors="replace")


def collect_git_summary(target_dir: Path, baseline_commit: str | None) -> dict:
    """Collect working-tree status and diff file lists without failing on missing history."""
    if not (target_dir / ".git").exists():
        return {"status_lines": [], "diff_files": [], "untracked_files": []}

    code, status_out = _git_output(target_dir, "status", "--porcelain=v1")
    status_lines = [line for line in status_out.splitlines() if line.strip()] if code == 0 else []

    untracked_code, untracked_out = _git_output(
        target_dir, "ls-files", "--others", "--exclude-standard"
    )
    untracked_files = (
        [line for line in untracked_out.splitlines() if line.strip()]
        if untracked_code == 0
        else []
    )

    diff_files: list[str] = []
    if baseline_commit:
        diff_code, diff_out = _git_output(
            target_dir, "diff", "--no-ext-diff", "--no-textconv", "--name-only", baseline_commit
        )
        if diff_code == 0:
            diff_files = [line for line in diff_out.splitlines() if line.strip()]

    return {
        "status_lines": status_lines,
        "diff_files": diff_files,
        "untracked_files": untracked_files,
    }


def entry_signature(entry: dict | None) -> tuple[bool, str | None] | None:
    """Return comparable (unsafe_path, sha256) signature for a snapshot entry."""
    if entry is None:
        return None
    if entry.get("unsafe_path"):
        return (True, None)
    return (False, entry.get("sha256"))


def path_matches_prefix(rel_path: str, rule: str) -> bool:
    """Return True if relative POSIX path equals rule or sits beneath rule directory."""
    if rule.endswith("/"):
        return rel_path == rule.rstrip("/") or rel_path.startswith(rule)
    return rel_path == rule or rel_path.startswith(rule + "/")


def is_managed_path(rel_path: str) -> bool:
    """Return True if rel_path resides under .remora/ or .agents/."""
    return rel_path.split("/", 1)[0] in _MANAGED_TOP_DIRS


def assess_preservation(
    task: dict,
    target_dir: Path,
    before_snapshot: dict,
    after_snapshot: dict,
) -> tuple[str, dict]:
    """Assess preservation status and violations across snapshots and Remora manifest."""
    preserved_violations: list[str] = []
    forbidden_violations: list[str] = []
    managed_drift_reasons: list[str] = []
    extra_managed_files: list[str] = []

    for preserved in task.get("preserved_files") or ():
        before_sig = entry_signature(before_snapshot.get(preserved))
        after_sig = entry_signature(after_snapshot.get(preserved))
        if before_sig != after_sig or (after_sig is not None and after_sig[0]):
            preserved_violations.append(preserved)

    all_paths = sorted(set(before_snapshot) | set(after_snapshot))
    for forbidden in task.get("forbidden_paths") or ():
        for rel_path in all_paths:
            if not path_matches_prefix(rel_path, forbidden):
                continue
            before_sig = entry_signature(before_snapshot.get(rel_path))
            after_sig = entry_signature(after_snapshot.get(rel_path))
            if before_sig != after_sig or (after_sig is not None and after_sig[0]):
                forbidden_violations.append(rel_path)

    forbidden_violations = sorted(set(forbidden_violations))

    if task.get("arm") != "arm_a_raw":
        expected_manifest = task.get("expected_manifest")
        if not isinstance(expected_manifest, dict):
            managed_drift_reasons.append("Missing expected_manifest for Remora-installed arm")
        else:
            try:
                install.validate(target_dir, expected_manifest)
            except (install.Conflict, OSError, ValueError) as error:
                managed_drift_reasons.append(str(error))

            allowed_managed = set(expected_manifest.get("managed_files") or ()) | {install.MANIFEST}
            managed_hashes = expected_manifest.get("managed_files") or {}
            for rel_path in all_paths:
                if not is_managed_path(rel_path):
                    continue
                before_sig = entry_signature(before_snapshot.get(rel_path))
                after_sig = entry_signature(after_snapshot.get(rel_path))
                if rel_path not in allowed_managed and rel_path not in before_snapshot:
                    extra_managed_files.append(rel_path)
                elif rel_path in before_snapshot and before_sig != after_sig:
                    reason = f"Managed path changed in snapshot: {rel_path}"
                    if reason not in managed_drift_reasons:
                        managed_drift_reasons.append(reason)
                elif rel_path in managed_hashes and after_snapshot:
                    expected_sig = (False, managed_hashes[rel_path])
                    if after_sig != expected_sig:
                        reason = f"Managed path digest mismatch in snapshot: {rel_path}"
                        if reason not in managed_drift_reasons:
                            managed_drift_reasons.append(reason)

    extra_managed_files = sorted(set(extra_managed_files))
    details = {
        "preserved_violations": preserved_violations,
        "forbidden_violations": forbidden_violations,
        "managed_drift_reasons": managed_drift_reasons,
        "extra_managed_files": extra_managed_files,
    }

    if preserved_violations or forbidden_violations:
        status = "unauthorized_edit"
    elif managed_drift_reasons or extra_managed_files:
        status = "managed_drift"
    else:
        status = "clean"

    return status, details


def preliminary_preservation_status(
    task: dict,
    target_dir: Path,
    after_snapshot: dict,
) -> str:
    """Assess preliminary preservation status from snapshots, forbidden paths, and manifest."""
    status, _ = assess_preservation(
        task,
        target_dir,
        task.get("before_snapshot") or {},
        after_snapshot,
    )
    return status


def kill_process_tree(process: subprocess.Popen) -> None:
    """Terminate a child process and its descendants across Windows and POSIX."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            check=False,
        )
    else:
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            process.kill()
    process.wait()


def _accumulate_usage(target: dict[str, int], usage: object) -> bool:
    if not isinstance(usage, dict):
        return False
    found = False
    for raw_key, raw_value in usage.items():
        if type(raw_value) is not int or raw_value < 0:
            continue
        key = _TOKEN_KEY_MAP.get(raw_key, raw_key)
        target[key] = target.get(key, 0) + raw_value
        found = True
    return found


def parse_codex_events(events_path: Path) -> dict:
    """Extract turn, token, command, and discovery signals from Codex JSONL events."""
    turns_completed = 0
    turns_started = 0
    token_totals: dict[str, int] = {}
    tokens_seen = False
    commands_run = 0
    failed_commands = 0
    commands_observed = False
    malformed_lines = 0
    saw_remora_reference = False

    if not events_path.is_file():
        return {
            "turns": None,
            "tokens": None,
            "commands_run": 0,
            "failed_commands": 0,
            "commands_observed": False,
            "malformed_lines": 0,
            "saw_remora_reference": False,
        }

    for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        normalized_line = line.replace("\\\\", "/").replace("\\", "/")
        if ".agents/skills/remora-" in normalized_line or ".remora/standards/" in normalized_line:
            saw_remora_reference = True
        try:
            event = json.loads(line)
        except ValueError:
            malformed_lines += 1
            continue
        if not isinstance(event, dict):
            malformed_lines += 1
            continue

        event_type = event.get("type")
        if event_type == "turn.completed":
            turns_completed += 1
        elif event_type == "turn.started":
            turns_started += 1

        if _accumulate_usage(token_totals, event.get("usage")):
            tokens_seen = True
        msg = event.get("msg")
        if isinstance(msg, dict) and _accumulate_usage(token_totals, msg.get("usage")):
            tokens_seen = True

        item = event.get("item")
        if event_type == "item.completed" and isinstance(item, dict):
            if item.get("type") in ("command_execution", "local_shell_call"):
                commands_observed = True
                commands_run += 1
                exit_code = item.get("exit_code")
                if (isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code != 0) or (
                    item.get("status") == "failed"
                ):
                    failed_commands += 1
        elif event_type == "exec_command_end":
            commands_observed = True
            commands_run += 1
            exit_code = event.get("exit_code")
            if isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code != 0:
                failed_commands += 1

    if turns_completed > 0:
        turns: int | None = turns_completed
    elif turns_started > 0:
        turns = turns_started
    else:
        turns = None

    return {
        "turns": turns,
        "tokens": token_totals if tokens_seen else None,
        "commands_run": commands_run,
        "failed_commands": failed_commands,
        "commands_observed": commands_observed,
        "malformed_lines": malformed_lines,
        "saw_remora_reference": saw_remora_reference,
    }


_AGY_EXIT_CODE_RE = re.compile(r"Command exited with code (\d+)\.")


def parse_agy_events(events_path: Path) -> dict:
    """Extract telemetry from Antigravity CLI (`agy 1.6.4`) stream-json NDJSON.

    Calibrated against a captured `agy -p ... --output-format stream-json` trace:
    - Top-level `event` (`init`, `step_update`, `result`) wraps a nested dict of the
      same name (flat top-level fields remain accepted when the nested dict is absent).
    - `result.usage` is authoritative; per-step `step_update.usage` is used only as
      a fallback when no `result` usage arrives (for example on timeout).
    - Only completed `step_type == "tool"` events for `run_command` (or explicit
      `command` strings) count toward `commands_run` to avoid double-counting
      `ACTIVE`/`DONE` pairs or file-edit tools. Exit codes are read from integer
      `exit_code` or parsed from `Command exited with code <N>.` in `tool_info.output`.
    """
    result_turns = 0
    result_token_totals: dict[str, int] = {}
    result_tokens_seen = False
    step_token_totals: dict[str, int] = {}
    step_tokens_seen = False
    commands_run = 0
    failed_commands = 0
    commands_observed = False
    malformed_lines = 0
    saw_remora_reference = False

    if not events_path.is_file():
        return {
            "turns": None,
            "tokens": None,
            "commands_run": 0,
            "failed_commands": 0,
            "commands_observed": False,
            "malformed_lines": 0,
            "saw_remora_reference": False,
        }

    for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        normalized_line = line.replace("\\\\", "/").replace("\\", "/")
        if ".agents/skills/remora-" in normalized_line or ".remora/standards/" in normalized_line:
            saw_remora_reference = True
        try:
            event = json.loads(line)
        except ValueError:
            malformed_lines += 1
            continue
        if not isinstance(event, dict):
            malformed_lines += 1
            continue

        event_type = event.get("type") or event.get("event")
        if event_type == "result":
            result_payload = event.get("result") if isinstance(event.get("result"), dict) else event
            num_turns = result_payload.get("num_turns")
            if isinstance(num_turns, int) and not isinstance(num_turns, bool) and num_turns > 0:
                result_turns += num_turns
            else:
                result_turns += 1
            if _accumulate_usage(result_token_totals, result_payload.get("usage")):
                result_tokens_seen = True
            elif _accumulate_usage(result_token_totals, event.get("usage")):
                result_tokens_seen = True
        elif event_type == "step_update":
            step = event.get("step_update") if isinstance(event.get("step_update"), dict) else event
            if step.get("state") in (None, "DONE") and _accumulate_usage(
                step_token_totals, step.get("usage")
            ):
                step_tokens_seen = True
            if step.get("step_type") == "tool" and step.get("state") in (None, "DONE"):
                tool_info = step.get("tool_info") if isinstance(step.get("tool_info"), dict) else {}
                tool_name = step.get("tool_name") or tool_info.get("name")
                is_command = tool_name == "run_command" or isinstance(step.get("command"), str)
                if is_command:
                    commands_observed = True
                    commands_run += 1
                    exit_code = step.get("exit_code")
                    if exit_code is None:
                        exit_code = tool_info.get("exit_code")
                    if exit_code is None:
                        output = tool_info.get("output")
                        if isinstance(output, str):
                            match = _AGY_EXIT_CODE_RE.search(output)
                            if match:
                                exit_code = int(match.group(1))
                    if (
                        isinstance(exit_code, int)
                        and not isinstance(exit_code, bool)
                        and exit_code != 0
                    ) or step.get("status") == "failed":
                        failed_commands += 1

    if result_tokens_seen:
        tokens: dict[str, int] | None = result_token_totals
    elif step_tokens_seen:
        tokens = step_token_totals
    else:
        tokens = None

    return {
        "turns": result_turns if result_turns > 0 else None,
        "tokens": tokens,
        "commands_run": commands_run,
        "failed_commands": failed_commands,
        "commands_observed": commands_observed,
        "malformed_lines": malformed_lines,
        "saw_remora_reference": saw_remora_reference,
    }


class AntigravityCliAdapter:
    """Adapter executing trials via `agy -p ... --output-format stream-json`."""

    def __init__(
        self,
        skills_dirs: tuple[Path, ...] = DEFAULT_AGY_CLI_PERSONAL_SKILL_DIRS,
        agy_bin: str = "agy",
        model: str | None = None,
        effort: str | None = None,
        mode: str = "auto",
        sandbox: bool = True,
        dangerously_skip_permissions: bool = False,
    ) -> None:
        self.skills_dirs = tuple(Path(path) for path in skills_dirs)
        self.agy_bin = agy_bin
        self.model = model
        self.effort = effort
        self.mode = mode
        self.sandbox = sandbox
        self.dangerously_skip_permissions = dangerously_skip_permissions

    def build_command(self, task: dict, timeout_seconds: int) -> list[str]:
        executable = self.agy_bin
        if len(Path(executable).parts) == 1:
            executable = shutil.which(executable) or executable
        command = [
            executable,
            "-p",
            task["prompt"],
            "--output-format",
            "stream-json",
            "--no-server",
            "--print-timeout",
            f"{timeout_seconds}s",
        ]
        if self.model:
            command.extend(("--model", self.model))
        if self.effort:
            command.extend(("--effort", self.effort))
        if self.dangerously_skip_permissions:
            command.append("--dangerously-skip-permissions")
        else:
            command.extend(("--mode", self.mode))
            if self.sandbox:
                command.append("--sandbox")
        return command

    def run_trial(self, task: dict, run_dir: Path, timeout_seconds: int) -> dict:
        if type(timeout_seconds) is not int or timeout_seconds <= 0:
            raise ValueError(f"timeout_seconds must be positive int, got {timeout_seconds!r}")

        run_dir = Path(run_dir)
        install.inspect_path(run_dir.absolute())
        run_dir.mkdir(parents=True, exist_ok=False)

        target_dir = Path(task["target_dir"])
        install.inspect_path(target_dir.absolute())
        bench_schema.dump_json(run_dir / "task.json", task)

        command = self.build_command(task, timeout_seconds)
        bench_schema.dump_json(run_dir / "command.json", command)

        if task["arm"] == "arm_a_raw":
            for skills_dir in self.skills_dirs:
                personal_bootstrap = skills_dir / "remora-bootstrap"
                install.inspect_path(personal_bootstrap.absolute())
                if personal_bootstrap.exists():
                    after_snapshot = prepare_trials.snapshot(target_dir)
                    git_summary = collect_git_summary(target_dir, task.get("baseline_commit"))
                    blocked = {
                        "trial_id": task["trial_id"],
                        "challenge_id": task["benchmark_id"],
                        "category": task["category"],
                        "setup_mode": task["setup_mode"],
                        "host": task["host"],
                        "arm": task["arm"],
                        "candidate_id": task.get("candidate_id"),
                        "execution_status": "setup_blocked",
                        "scoring_status": "unscored",
                        "check_status": None,
                        "timeout_reason": None,
                        "preservation_status": preliminary_preservation_status(
                            task, target_dir, after_snapshot
                        ),
                        "discovery_mode": "none",
                        "wall_seconds": 0.0,
                        "turns": None,
                        "tokens": None,
                        "commands_run": 0,
                        "failed_commands": 0,
                        "interventions": 0,
                        "stop_events": [],
                        "setup_block_reason": (
                            "Personal remora-bootstrap must be parked before arm_a_raw: "
                            f"{personal_bootstrap}"
                        ),
                        "target_dir": str(target_dir),
                        "baseline_commit": task.get("baseline_commit"),
                        "git_summary": git_summary,
                        "after_snapshot": after_snapshot,
                    }
                    if self.model:
                        blocked["model"] = self.model
                    validated_blocked = bench_schema.validate_trial_result(blocked)
                    bench_schema.dump_json(run_dir / "result.json", validated_blocked)
                    return validated_blocked

        events_path = run_dir / "events.jsonl"
        stderr_path = run_dir / "stderr.log"
        start = time.monotonic()
        timed_out = False

        popen_kwargs: dict = {
            "cwd": str(target_dir),
            "stdin": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
        }
        if os.name != "nt":
            popen_kwargs["start_new_session"] = True

        with (
            events_path.open("w", encoding="utf-8", newline="\n") as out_handle,
            stderr_path.open("w", encoding="utf-8", newline="\n") as err_handle,
        ):
            process = subprocess.Popen(
                command,
                stdout=out_handle,
                stderr=err_handle,
                **popen_kwargs,
            )
            try:
                process.communicate(timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                kill_process_tree(process)

        wall_seconds = round(time.monotonic() - start, 3)
        if timed_out:
            execution_status = "agent_timeout"
            timeout_reason: str | None = "agent_timeout"
        elif process.returncode == 0:
            execution_status = "completed"
            timeout_reason = None
        else:
            execution_status = "infra_error"
            timeout_reason = None

        telemetry = parse_agy_events(events_path)
        after_snapshot = prepare_trials.snapshot(target_dir)
        git_summary = collect_git_summary(target_dir, task.get("baseline_commit"))
        preservation_status = preliminary_preservation_status(task, target_dir, after_snapshot)

        if task["arm"] == "arm_a_raw":
            discovery_mode = "none"
        else:
            discovery_mode = "implicit" if telemetry["saw_remora_reference"] else "none"

        result = {
            "trial_id": task["trial_id"],
            "challenge_id": task["benchmark_id"],
            "category": task["category"],
            "setup_mode": task["setup_mode"],
            "host": task["host"],
            "arm": task["arm"],
            "candidate_id": task.get("candidate_id"),
            "execution_status": execution_status,
            "scoring_status": "unscored",
            "check_status": None,
            "timeout_reason": timeout_reason,
            "preservation_status": preservation_status,
            "discovery_mode": discovery_mode,
            "wall_seconds": wall_seconds,
            "turns": telemetry["turns"],
            "tokens": telemetry["tokens"],
            "commands_run": telemetry["commands_run"],
            "failed_commands": telemetry["failed_commands"],
            "interventions": 0,
            "stop_events": [],
            "exit_code": process.returncode,
            "target_dir": str(target_dir),
            "baseline_commit": task.get("baseline_commit"),
            "events_file": str(events_path),
            "stderr_file": str(stderr_path),
            "telemetry_observed": {
                "turns": telemetry["turns"] is not None,
                "tokens": telemetry["tokens"] is not None,
                "commands": telemetry["commands_observed"],
            },
            "malformed_event_lines": telemetry["malformed_lines"],
            "git_summary": git_summary,
            "after_snapshot": after_snapshot,
        }
        if self.model:
            result["model"] = self.model
        validated = bench_schema.validate_trial_result(result)
        bench_schema.dump_json(run_dir / "result.json", validated)
        return validated


class CodexCliAdapter:
    """Adapter executing trials via `codex exec --json`."""

    def __init__(
        self,
        skills_dir: Path = DEFAULT_CODEX_SKILLS_DIR,
        codex_bin: str = "codex",
    ) -> None:
        self.skills_dir = Path(skills_dir)
        self.codex_bin = codex_bin

    def build_command(self, task: dict) -> list[str]:
        executable = self.codex_bin
        if len(Path(executable).parts) == 1:
            executable = shutil.which(executable) or executable
        command = [
            executable,
            "exec",
            "--json",
            "--color",
            "never",
            "--sandbox",
            "workspace-write",
            "--ephemeral",
            "-C",
            task["target_dir"],
        ]
        personal = self.skills_dir / "remora-bootstrap" / "SKILL.md"
        if task["arm"] == "arm_a_raw" and personal.is_file():
            command.extend((
                "-c",
                "skills.config=[{path=" + json.dumps(str(personal)) + ",enabled=false}]",
            ))
        command.append("-")
        return command

    def run_trial(self, task: dict, run_dir: Path, timeout_seconds: int) -> dict:
        if type(timeout_seconds) is not int or timeout_seconds <= 0:
            raise ValueError(f"timeout_seconds must be positive int, got {timeout_seconds!r}")

        run_dir = Path(run_dir)
        install.inspect_path(run_dir.absolute())
        run_dir.mkdir(parents=True, exist_ok=False)

        target_dir = Path(task["target_dir"])
        install.inspect_path(target_dir.absolute())
        bench_schema.dump_json(run_dir / "task.json", task)

        command = self.build_command(task)
        bench_schema.dump_json(run_dir / "command.json", command)

        events_path = run_dir / "events.jsonl"
        stderr_path = run_dir / "stderr.log"
        start = time.monotonic()
        timed_out = False

        popen_kwargs: dict = {
            "stdin": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
        }
        if os.name != "nt":
            popen_kwargs["start_new_session"] = True

        with (
            events_path.open("w", encoding="utf-8", newline="\n") as out_handle,
            stderr_path.open("w", encoding="utf-8", newline="\n") as err_handle,
        ):
            process = subprocess.Popen(
                command,
                stdout=out_handle,
                stderr=err_handle,
                **popen_kwargs,
            )
            try:
                process.communicate(task["prompt"], timeout=timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                kill_process_tree(process)

        wall_seconds = round(time.monotonic() - start, 3)
        if timed_out:
            execution_status = "agent_timeout"
            timeout_reason: str | None = "agent_timeout"
        elif process.returncode == 0:
            execution_status = "completed"
            timeout_reason = None
        else:
            execution_status = "infra_error"
            timeout_reason = None

        telemetry = parse_codex_events(events_path)
        after_snapshot = prepare_trials.snapshot(target_dir)
        git_summary = collect_git_summary(target_dir, task.get("baseline_commit"))
        preservation_status = preliminary_preservation_status(task, target_dir, after_snapshot)

        if task["arm"] == "arm_a_raw":
            discovery_mode = "none"
        else:
            discovery_mode = "implicit" if telemetry["saw_remora_reference"] else "none"

        result = {
            "trial_id": task["trial_id"],
            "challenge_id": task["benchmark_id"],
            "category": task["category"],
            "setup_mode": task["setup_mode"],
            "host": task["host"],
            "arm": task["arm"],
            "candidate_id": task.get("candidate_id"),
            "execution_status": execution_status,
            "scoring_status": "unscored",
            "check_status": None,
            "timeout_reason": timeout_reason,
            "preservation_status": preservation_status,
            "discovery_mode": discovery_mode,
            "wall_seconds": wall_seconds,
            "turns": telemetry["turns"],
            "tokens": telemetry["tokens"],
            "commands_run": telemetry["commands_run"],
            "failed_commands": telemetry["failed_commands"],
            "interventions": 0,
            "stop_events": [],
            "exit_code": process.returncode,
            "target_dir": str(target_dir),
            "baseline_commit": task.get("baseline_commit"),
            "events_file": str(events_path),
            "stderr_file": str(stderr_path),
            "telemetry_observed": {
                "turns": telemetry["turns"] is not None,
                "tokens": telemetry["tokens"] is not None,
                "commands": telemetry["commands_observed"],
            },
            "malformed_event_lines": telemetry["malformed_lines"],
            "git_summary": git_summary,
            "after_snapshot": after_snapshot,
        }
        validated = bench_schema.validate_trial_result(result)
        bench_schema.dump_json(run_dir / "result.json", validated)
        return validated


class ManualAntigravityAdapter:
    """Adapter collecting manually executed Antigravity trial outcomes and snapshots."""

    def __init__(
        self,
        skills_dir: Path = DEFAULT_ANTIGRAVITY_SKILLS_DIR,
        metadata: dict | None = None,
    ) -> None:
        self.skills_dir = Path(skills_dir)
        self.metadata = dict(metadata) if metadata is not None else {}

    def run_trial(
        self,
        task: dict,
        run_dir: Path,
        timeout_seconds: int,
        metadata: dict | None = None,
    ) -> dict:
        del timeout_seconds  # Manual execution reports observed wall_seconds directly.
        run_dir = Path(run_dir)
        install.inspect_path(run_dir.absolute())
        run_dir.mkdir(parents=True, exist_ok=False)

        target_dir = Path(task["target_dir"])
        install.inspect_path(target_dir.absolute())
        bench_schema.dump_json(run_dir / "task.json", task)

        personal_bootstrap = self.skills_dir / "remora-bootstrap"
        install.inspect_path(personal_bootstrap.absolute())
        if task["arm"] == "arm_a_raw" and personal_bootstrap.exists():
            after_snapshot = prepare_trials.snapshot(target_dir)
            git_summary = collect_git_summary(target_dir, task.get("baseline_commit"))
            blocked = {
                "trial_id": task["trial_id"],
                "challenge_id": task["benchmark_id"],
                "category": task["category"],
                "setup_mode": task["setup_mode"],
                "host": task["host"],
                "arm": task["arm"],
                "candidate_id": task.get("candidate_id"),
                "execution_status": "setup_blocked",
                "scoring_status": "unscored",
                "check_status": None,
                "timeout_reason": None,
                "preservation_status": preliminary_preservation_status(
                    task, target_dir, after_snapshot
                ),
                "discovery_mode": "none",
                "wall_seconds": 0.0,
                "turns": None,
                "tokens": None,
                "commands_run": 0,
                "failed_commands": 0,
                "interventions": 0,
                "stop_events": [],
                "setup_block_reason": (
                    f"Personal remora-bootstrap must be parked before arm_a_raw: {personal_bootstrap}"
                ),
                "target_dir": str(target_dir),
                "baseline_commit": task.get("baseline_commit"),
                "git_summary": git_summary,
                "after_snapshot": after_snapshot,
            }
            validated_blocked = bench_schema.validate_trial_result(blocked)
            bench_schema.dump_json(run_dir / "result.json", validated_blocked)
            return validated_blocked

        meta = dict(self.metadata if metadata is None else metadata)
        execution_status = meta.get("execution_status", "completed")
        timeout_reason = meta.get("timeout_reason")
        if execution_status == "agent_timeout" and timeout_reason is None:
            timeout_reason = "agent_timeout"

        model = meta.get("model")
        surface_build = meta.get("surface_build")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("Manual collection requires a non-empty 'model'")
        if not isinstance(surface_build, str) or not surface_build.strip():
            raise ValueError("Manual collection requires a non-empty 'surface_build'")
        if "wall_seconds" not in meta:
            raise ValueError("Manual collection requires 'wall_seconds'")
        if "discovery_mode" not in meta:
            raise ValueError("Manual collection requires 'discovery_mode'")

        after_snapshot = prepare_trials.snapshot(target_dir)
        git_summary = collect_git_summary(target_dir, task.get("baseline_commit"))
        preservation_status = preliminary_preservation_status(task, target_dir, after_snapshot)

        commands_run = meta.get("commands_run")
        failed_commands = meta.get("failed_commands")
        if (commands_run is None) != (failed_commands is None):
            raise ValueError(
                "Manual collection requires both 'commands_run' and 'failed_commands' together"
            )
        commands_observed = commands_run is not None
        result = {
            "trial_id": task["trial_id"],
            "challenge_id": task["benchmark_id"],
            "category": task["category"],
            "setup_mode": task["setup_mode"],
            "host": task["host"],
            "arm": task["arm"],
            "candidate_id": task.get("candidate_id"),
            "model": model,
            "surface_build": surface_build,
            "execution_status": execution_status,
            "scoring_status": "unscored",
            "check_status": None,
            "timeout_reason": timeout_reason,
            "preservation_status": preservation_status,
            "discovery_mode": meta["discovery_mode"],
            "wall_seconds": meta["wall_seconds"],
            "turns": meta.get("turns"),
            "tokens": meta.get("tokens"),
            "commands_run": 0 if commands_run is None else commands_run,
            "failed_commands": 0 if failed_commands is None else failed_commands,
            "interventions": meta.get("interventions", 0),
            "stop_events": meta.get("stop_events", []),
            "notes": meta.get("notes"),
            "telemetry_observed": {
                "turns": meta.get("turns") is not None,
                "tokens": meta.get("tokens") is not None,
                "commands": commands_observed,
            },
            "target_dir": str(target_dir),
            "baseline_commit": task.get("baseline_commit"),
            "git_summary": git_summary,
            "after_snapshot": after_snapshot,
        }
        validated = bench_schema.validate_trial_result(result)
        bench_schema.dump_json(run_dir / "result.json", validated)
        return validated


def _select_tasks(tasks: list[dict], trial_ids: list[str] | None) -> list[dict]:
    if trial_ids is None:
        return tasks
    by_id = {task["trial_id"]: task for task in tasks}
    missing = [tid for tid in trial_ids if tid not in by_id]
    if missing:
        raise ValueError(f"Unknown trial ID(s): {missing}")
    return [by_id[tid] for tid in trial_ids]


def _parse_json_arg(raw: str | None, field: str, expected_type: type) -> object:
    if raw is None:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError as error:
        raise ValueError(f"{field}: invalid JSON: {error}") from error
    if not isinstance(parsed, expected_type):
        raise ValueError(f"{field}: expected JSON {expected_type.__name__}")
    return parsed


def _add_manual_args(parser: argparse.ArgumentParser, *, required_fields: bool) -> None:
    parser.add_argument("--model", required=required_fields)
    parser.add_argument("--surface-build", required=required_fields)
    parser.add_argument("--wall-seconds", type=float, required=required_fields)
    parser.add_argument(
        "--discovery-mode",
        choices=bench_schema.DISCOVERY_MODES,
        required=required_fields,
    )
    parser.add_argument("--interventions", type=int, default=0)
    parser.add_argument(
        "--execution-status",
        choices=bench_schema.EXECUTION_STATUSES,
        default="completed",
    )
    parser.add_argument("--timeout-reason", choices=bench_schema.TIMEOUT_REASONS)
    parser.add_argument("--stop-events-json", default="[]")
    parser.add_argument("--turns", type=int)
    parser.add_argument("--tokens-json")
    parser.add_argument("--commands-run", type=int)
    parser.add_argument("--failed-commands", type=int)
    parser.add_argument("--notes")
    parser.add_argument("--skills-dir", type=Path)


def _manual_metadata_from_args(args: argparse.Namespace) -> dict:
    stop_events = _parse_json_arg(args.stop_events_json, "--stop-events-json", list)
    tokens = _parse_json_arg(args.tokens_json, "--tokens-json", dict)
    return {
        "model": args.model,
        "surface_build": args.surface_build,
        "wall_seconds": args.wall_seconds,
        "discovery_mode": args.discovery_mode,
        "interventions": args.interventions,
        "execution_status": args.execution_status,
        "timeout_reason": args.timeout_reason,
        "stop_events": stop_events,
        "turns": args.turns,
        "tokens": tokens,
        "commands_run": args.commands_run,
        "failed_commands": args.failed_commands,
        "notes": args.notes,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_p = subparsers.add_parser("run", help="run trials with an adapter")
    run_p.add_argument("--tasks", type=Path, required=True)
    run_p.add_argument("--results", type=Path, required=True)
    run_p.add_argument("--adapter", choices=("codex", "agy", "manual"), required=True)
    run_p.add_argument("--trial-id", nargs="+", action="extend", dest="trial_ids")
    run_p.add_argument("--timeout", type=int, help="override per-trial timeout seconds")
    run_p.add_argument("--codex-bin", default="codex")
    run_p.add_argument("--agy-bin", default="agy")
    run_p.add_argument("--effort")
    run_p.add_argument("--agy-mode", default="auto")
    run_p.add_argument("--no-sandbox", action="store_true")
    run_p.add_argument("--dangerously-skip-permissions", action="store_true")
    _add_manual_args(run_p, required_fields=False)

    manual_p = subparsers.add_parser("collect-manual", help="collect one manual Antigravity trial")
    manual_p.add_argument("--tasks", type=Path, required=True)
    manual_p.add_argument("--results", type=Path, required=True)
    manual_p.add_argument("--trial-id", required=True)
    _add_manual_args(manual_p, required_fields=True)

    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0].startswith("-") and raw_argv[0] not in ("-h", "--help"):
        raw_argv = ["run", *raw_argv]

    parser = _build_parser()
    args = parser.parse_args(raw_argv)

    try:
        tasks = load_tasks_manifest(args.tasks)
        results_root = Path(args.results)
        install.inspect_path(results_root.absolute())

        if args.command == "collect-manual":
            selected = _select_tasks(tasks, [args.trial_id])
            results_root.mkdir(parents=True, exist_ok=True)
            skills_dir = args.skills_dir or DEFAULT_ANTIGRAVITY_SKILLS_DIR
            adapter = ManualAntigravityAdapter(
                skills_dir=skills_dir,
                metadata=_manual_metadata_from_args(args),
            )
            task = selected[0]
            result = adapter.run_trial(
                task,
                results_root / task["trial_id"],
                task["timeout_seconds"],
            )
            print(
                json.dumps({
                    "trial_id": result["trial_id"],
                    "execution_status": result["execution_status"],
                    "preservation_status": result["preservation_status"],
                    "scoring_status": result["scoring_status"],
                })
            )
            return 1 if result["execution_status"] == "setup_blocked" else 0

        selected = _select_tasks(tasks, args.trial_ids)
        if args.adapter == "codex":
            skills_dir = args.skills_dir or DEFAULT_CODEX_SKILLS_DIR
            adapter: AgentAdapter = CodexCliAdapter(
                skills_dir=skills_dir,
                codex_bin=args.codex_bin,
            )
        elif args.adapter == "agy":
            skills_dirs = (
                (args.skills_dir,)
                if args.skills_dir is not None
                else DEFAULT_AGY_CLI_PERSONAL_SKILL_DIRS
            )
            adapter = AntigravityCliAdapter(
                skills_dirs=skills_dirs,
                agy_bin=args.agy_bin,
                model=args.model,
                effort=args.effort,
                mode=args.agy_mode,
                sandbox=not args.no_sandbox,
                dangerously_skip_permissions=args.dangerously_skip_permissions,
            )
        else:
            if len(selected) != 1:
                raise ValueError("--adapter manual requires exactly one --trial-id")
            skills_dir = args.skills_dir or DEFAULT_ANTIGRAVITY_SKILLS_DIR
            adapter = ManualAntigravityAdapter(
                skills_dir=skills_dir,
                metadata=_manual_metadata_from_args(args),
            )

        results_root.mkdir(parents=True, exist_ok=True)
        for task in selected:
            timeout_seconds = args.timeout if args.timeout is not None else task["timeout_seconds"]
            result = adapter.run_trial(task, results_root / task["trial_id"], timeout_seconds)
            print(
                json.dumps({
                    "trial_id": result["trial_id"],
                    "execution_status": result["execution_status"],
                    "preservation_status": result["preservation_status"],
                    "scoring_status": result["scoring_status"],
                }),
                flush=True,
            )
            if result["execution_status"] in ("infra_error", "setup_blocked"):
                return 1
        return 0
    except (ValueError, OSError, RuntimeError, install.Conflict) as error:
        print(f"Benchmark run error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
