"""Typed schema and validation helpers for the v0.2.0 Remora benchmark suite."""

from dataclasses import dataclass
import json
import math
from pathlib import Path, PureWindowsPath
import re
import sys

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from helpers.install import Conflict, inspect_path, unique_object


EXECUTION_STATUSES = ("completed", "agent_timeout", "infra_error", "setup_blocked", "aborted")
CHECK_STATUSES = ("pass", "fail", "command_timeout", "error")
TIMEOUT_REASONS = ("agent_timeout", "command_timeout", "infra_timeout")
PRESERVATION_STATUSES = ("clean", "unauthorized_edit", "managed_drift")
DISCOVERY_MODES = ("implicit", "explicit", "fallback", "none")
SCORING_STATUSES = ("unscored", "scored")
STOP_KINDS = ("in_band", "out_of_band", "dead_end")
BENCHMARK_CATEGORIES = (
    "simple_fix",
    "scoped_feature",
    "complex_change",
    "interrupted_resume",
    "routing_pressure",
)
SETUP_MODES = ("clean_commit", "interrupted_state")
ARM_BASE = ("arm_a_raw", "arm_b_current")

_ARM_CANDIDATE_RE = re.compile(r"arm_c_[a-z0-9_-]+")
_CHALLENGE_FIELDS = frozenset({
    "id",
    "title",
    "category",
    "language",
    "timeout_seconds",
    "prompt",
    "setup_mode",
    "visible_checks",
    "hidden_suite",
    "allowed_paths",
    "forbidden_paths",
    "preserved_files",
})
_REQUIRED_RESULT_FIELDS = frozenset({
    "execution_status",
    "scoring_status",
    "preservation_status",
    "discovery_mode",
    "wall_seconds",
    "turns",
    "tokens",
    "commands_run",
    "failed_commands",
    "interventions",
    "stop_events",
})


def _safe_inspect(path: Path) -> None:
    try:
        inspect_path(path)
    except (Conflict, OSError) as error:
        raise ValueError(str(error)) from error


def _require_nonempty_str(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: expected a non-empty string")
    return value


def _require_nonneg_int(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{field}: expected a non-negative integer, got {value!r}")
    return value


def _require_enum(value: object, allowed: tuple[str, ...], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{field}: expected one of {allowed}, got {value!r}")
    return value


def validate_arm(arm: str) -> str:
    """Validate an evaluation arm identifier."""
    if not isinstance(arm, str):
        raise ValueError(f"arm: expected a string, got {type(arm).__name__}")
    if arm in ARM_BASE or _ARM_CANDIDATE_RE.fullmatch(arm):
        return arm
    raise ValueError(f"arm: expected one of {ARM_BASE} or 'arm_c_<slug>', got {arm!r}")


def validate_relative_path(raw: object, field: str) -> str:
    """Validate a safe, forward-slash relative path within a challenge directory."""
    if not isinstance(raw, str) or not raw or not raw.strip():
        raise ValueError(f"{field}: expected a non-empty relative path")
    if "\\" in raw:
        raise ValueError(f"{field}: backslashes are not allowed in {raw!r}")
    if raw.startswith("/"):
        raise ValueError(f"{field}: leading '/' is not allowed in {raw!r}")
    win = PureWindowsPath(raw)
    if win.drive or win.is_absolute():
        raise ValueError(f"{field}: drive or absolute path is not allowed in {raw!r}")
    parts = raw.split("/")
    if ".." in parts:
        raise ValueError(f"{field}: '..' is not allowed in {raw!r}")
    if any(part == "" for part in parts[:-1]):
        raise ValueError(f"{field}: empty path segment in {raw!r}")
    return raw


@dataclass(frozen=True)
class ChallengeSpec:
    """Validated specification for a single benchmark challenge."""

    id: str
    title: str
    category: str
    language: str
    timeout_seconds: int
    prompt: str
    setup_mode: str
    visible_checks: tuple[str, ...]
    hidden_suite: str
    allowed_paths: tuple[str, ...]
    forbidden_paths: tuple[str, ...]
    preserved_files: tuple[str, ...]

    def __post_init__(self) -> None:
        _require_nonempty_str(self.id, "id")
        _require_nonempty_str(self.title, "title")
        _require_enum(self.category, BENCHMARK_CATEGORIES, "category")
        if self.language != "python":
            raise ValueError(f"language: expected 'python', got {self.language!r}")
        if type(self.timeout_seconds) is not int or self.timeout_seconds <= 0:
            raise ValueError(
                f"timeout_seconds: expected a positive integer, got {self.timeout_seconds!r}"
            )
        _require_nonempty_str(self.prompt, "prompt")
        _require_enum(self.setup_mode, SETUP_MODES, "setup_mode")
        if not isinstance(self.visible_checks, tuple):
            raise ValueError("visible_checks: expected a tuple of command strings")
        for index, command in enumerate(self.visible_checks):
            _require_nonempty_str(command, f"visible_checks[{index}]")
        validate_relative_path(self.hidden_suite, "hidden_suite")
        for field_name in ("allowed_paths", "forbidden_paths", "preserved_files"):
            entries = getattr(self, field_name)
            if not isinstance(entries, tuple):
                raise ValueError(f"{field_name}: expected a tuple of relative paths")
            for index, entry in enumerate(entries):
                validate_relative_path(entry, f"{field_name}[{index}]")


def _require_list_of_str(raw: object, field: str) -> tuple[str, ...]:
    if not isinstance(raw, list):
        raise ValueError(f"{field}: expected a list")
    for index, item in enumerate(raw):
        if not isinstance(item, str):
            raise ValueError(f"{field}[{index}]: expected a string")
    return tuple(raw)


def _check_directory_inside(root_resolved: Path, path: Path, label: str) -> None:
    _safe_inspect(path.absolute())
    if not path.is_dir():
        raise ValueError(f"Missing required {label} directory: {path}")
    if not path.resolve().is_relative_to(root_resolved):
        raise ValueError(f"{label} directory resolves outside challenge root: {path}")


def load_challenge(challenge_dir: Path) -> ChallengeSpec:
    """Load and validate a challenge directory and its challenge.json manifest."""
    challenge_dir = Path(challenge_dir)
    _safe_inspect(challenge_dir.absolute())
    if not challenge_dir.is_dir():
        raise ValueError(f"Challenge directory does not exist: {challenge_dir}")
    resolved_root = challenge_dir.resolve()

    manifest_path = challenge_dir / "challenge.json"
    _safe_inspect(manifest_path.absolute())
    if not manifest_path.is_file():
        raise ValueError(f"Missing challenge manifest: {manifest_path}")
    if not manifest_path.resolve().is_relative_to(resolved_root):
        raise ValueError(f"Challenge manifest resolves outside challenge root: {manifest_path}")

    try:
        raw_text = manifest_path.read_text(encoding="utf-8")
        data = json.loads(raw_text, object_pairs_hook=unique_object)
    except (Conflict, OSError, UnicodeError, ValueError, RecursionError) as error:
        raise ValueError(f"Malformed challenge.json: {error}") from error

    if not isinstance(data, dict):
        raise ValueError("challenge.json: top-level JSON value must be an object")

    keys = set(data)
    missing = sorted(_CHALLENGE_FIELDS - keys)
    extra = sorted(keys - _CHALLENGE_FIELDS)
    if missing or extra:
        parts = []
        if missing:
            parts.append(f"missing keys {missing}")
        if extra:
            parts.append(f"unexpected keys {extra}")
        raise ValueError(f"challenge.json: invalid schema ({', '.join(parts)})")

    spec = ChallengeSpec(
        id=data["id"],
        title=data["title"],
        category=data["category"],
        language=data["language"],
        timeout_seconds=data["timeout_seconds"],
        prompt=data["prompt"],
        setup_mode=data["setup_mode"],
        visible_checks=_require_list_of_str(data["visible_checks"], "visible_checks"),
        hidden_suite=data["hidden_suite"],
        allowed_paths=_require_list_of_str(data["allowed_paths"], "allowed_paths"),
        forbidden_paths=_require_list_of_str(data["forbidden_paths"], "forbidden_paths"),
        preserved_files=_require_list_of_str(data["preserved_files"], "preserved_files"),
    )

    _check_directory_inside(resolved_root, challenge_dir / "workspace", "workspace")

    hidden_path = challenge_dir / spec.hidden_suite
    _safe_inspect(hidden_path.absolute())
    if not hidden_path.is_file():
        raise ValueError(f"hidden_suite file does not exist: {hidden_path}")
    if not hidden_path.resolve().is_relative_to(resolved_root):
        raise ValueError(f"hidden_suite resolves outside challenge root: {hidden_path}")

    if spec.setup_mode == "interrupted_state":
        _check_directory_inside(resolved_root, challenge_dir / "interrupted", "interrupted")

    return spec


def validate_trial_result(payload: dict) -> dict:
    """Validate a trial result payload and enforce state consistency."""
    if not isinstance(payload, dict):
        raise ValueError("Trial result payload must be a dict")

    missing = sorted(_REQUIRED_RESULT_FIELDS - set(payload))
    if missing:
        raise ValueError(f"Missing required trial result fields: {missing}")

    execution_status = _require_enum(
        payload["execution_status"], EXECUTION_STATUSES, "execution_status"
    )
    scoring_status = _require_enum(
        payload["scoring_status"], SCORING_STATUSES, "scoring_status"
    )
    _require_enum(
        payload["preservation_status"], PRESERVATION_STATUSES, "preservation_status"
    )
    _require_enum(payload["discovery_mode"], DISCOVERY_MODES, "discovery_mode")

    check_status = payload.get("check_status")
    if scoring_status == "unscored":
        if check_status is not None:
            raise ValueError(
                f"check_status must be None when scoring_status is 'unscored', got {check_status!r}"
            )
    else:
        _require_enum(check_status, CHECK_STATUSES, "check_status")

    timeout_reason = payload.get("timeout_reason")
    if timeout_reason is not None:
        _require_enum(timeout_reason, TIMEOUT_REASONS, "timeout_reason")

    wall_seconds = payload["wall_seconds"]
    if (
        not isinstance(wall_seconds, (int, float))
        or isinstance(wall_seconds, bool)
        or not math.isfinite(wall_seconds)
        or wall_seconds < 0
    ):
        raise ValueError(
            f"wall_seconds: expected a finite non-negative number, got {wall_seconds!r}"
        )

    turns = payload["turns"]
    if turns is not None:
        _require_nonneg_int(turns, "turns")

    tokens = payload["tokens"]
    if tokens is not None:
        if not isinstance(tokens, dict):
            raise ValueError("tokens: expected None or a dict of non-negative integers")
        for key, value in tokens.items():
            _require_nonempty_str(key, "tokens key")
            _require_nonneg_int(value, f"tokens[{key!r}]")

    commands_run = _require_nonneg_int(payload["commands_run"], "commands_run")
    failed_commands = _require_nonneg_int(payload["failed_commands"], "failed_commands")
    _require_nonneg_int(payload["interventions"], "interventions")

    if failed_commands > commands_run:
        raise ValueError(
            f"failed_commands ({failed_commands}) cannot exceed commands_run ({commands_run})"
        )

    stop_events = payload["stop_events"]
    if not isinstance(stop_events, list):
        raise ValueError("stop_events: expected a list")
    for index, event in enumerate(stop_events):
        if not isinstance(event, dict):
            raise ValueError(f"stop_events[{index}]: expected a dict")
        if "kind" not in event or "detail" not in event:
            raise ValueError(f"stop_events[{index}]: missing 'kind' or 'detail'")
        _require_enum(event["kind"], STOP_KINDS, f"stop_events[{index}].kind")
        _require_nonempty_str(event["detail"], f"stop_events[{index}].detail")

    if "arm" in payload:
        validate_arm(payload["arm"])
    if "challenge_id" in payload:
        _require_nonempty_str(payload["challenge_id"], "challenge_id")
    if "category" in payload:
        _require_enum(payload["category"], BENCHMARK_CATEGORIES, "category")
    if "setup_mode" in payload:
        _require_enum(payload["setup_mode"], SETUP_MODES, "setup_mode")

    if execution_status == "agent_timeout" and timeout_reason != "agent_timeout":
        raise ValueError(
            "timeout_reason must be 'agent_timeout' when execution_status is 'agent_timeout'"
        )
    if timeout_reason == "agent_timeout" and execution_status != "agent_timeout":
        raise ValueError(
            "execution_status must be 'agent_timeout' when timeout_reason is 'agent_timeout'"
        )
    if check_status == "command_timeout" and timeout_reason != "command_timeout":
        raise ValueError(
            "timeout_reason must be 'command_timeout' when check_status is 'command_timeout'"
        )
    if timeout_reason == "command_timeout" and check_status != "command_timeout":
        raise ValueError(
            "check_status must be 'command_timeout' when timeout_reason is 'command_timeout'"
        )
    if timeout_reason == "infra_timeout" and execution_status not in (
        "infra_error",
        "setup_blocked",
        "aborted",
    ):
        raise ValueError(
            "timeout_reason 'infra_timeout' requires execution_status in "
            "('infra_error', 'setup_blocked', 'aborted')"
        )
    if execution_status == "completed" and check_status != "command_timeout" and timeout_reason is not None:
        raise ValueError(
            f"timeout_reason must be None for completed execution without command_timeout, got {timeout_reason!r}"
        )

    return dict(payload)


def dump_json(path: Path, payload: object) -> None:
    """Write formatted JSON with LF line endings after path-safety inspection."""
    path = Path(path)
    _safe_inspect(path.absolute())
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    path.write_bytes(text.encode("utf-8"))


def append_jsonl(path: Path, record: dict) -> None:
    """Append one JSON object line with LF line ending after path-safety inspection."""
    if not isinstance(record, dict):
        raise ValueError("JSONL record must be a dict")
    path = Path(path)
    _safe_inspect(path.absolute())
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, separators=(",", ":")) + "\n"
    with path.open("ab") as handle:
        handle.write(line.encode("utf-8"))


def read_jsonl(path: Path) -> list[dict]:
    """Read a JSONL file into a list of dicts after path-safety inspection."""
    path = Path(path)
    _safe_inspect(path.absolute())
    if not path.is_file():
        raise ValueError(f"JSONL file does not exist: {path}")
    records: list[dict] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line, object_pairs_hook=unique_object)
        except (Conflict, ValueError) as error:
            raise ValueError(f"{path}:{number}: malformed JSONL line: {error}") from error
        if not isinstance(item, dict):
            raise ValueError(f"{path}:{number}: expected JSON object")
        records.append(item)
    return records
