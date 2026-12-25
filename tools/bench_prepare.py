"""Prepare isolated v0.2.0 benchmark trials and manage personal bootstrap parking."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

_REPO_ROOT = str(Path(__file__).resolve().parents[1])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from helpers import install
from tools import bench_schema
from tools import prepare_trials


ROUTING_HEADING = "## Remora workflow"
ROUTING_LINE = (
    "For multi-step work, read .remora/standards/engineering.md "
    "and apply the relevant workflow under .agents/skills/."
)
ROUTING_BLOCK = f"{ROUTING_HEADING}\n\n{ROUTING_LINE}"

DEFAULT_SKILLS_DIR = Path.home() / ".gemini" / "config" / "skills"
DEFAULT_BACKUP_DIR = Path.home() / ".gemini" / "config" / ".remora-bootstrap-parked"
PARKING_MANIFEST = "parking-manifest.json"


def _git(directory: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(directory), *args],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed in {directory}: {detail}")
    return result.stdout.decode("utf-8", errors="replace")


def _init_git_repo(target: Path) -> None:
    _git(target, "init", "--quiet")
    _git(target, "config", "core.autocrlf", "false")
    _git(target, "config", "gc.auto", "0")
    _git(target, "config", "maintenance.auto", "false")


def _commit_all(target: Path, message: str, *, allow_empty: bool = False) -> str:
    _git(target, "add", "-A")
    args = [
        "-c",
        "user.name=Remora Benchmark",
        "-c",
        "user.email=benchmark@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
    ]
    if allow_empty:
        args.append("--allow-empty")
    args.extend(["-m", message])
    _git(target, *args)
    return _git(target, "rev-parse", "HEAD").strip()


def _collect_safe_files(root: Path) -> dict[str, bytes]:
    """Read every regular file under root after rejecting links, reparse points, and escapes."""
    install.inspect_path(root.absolute())
    if not root.is_dir():
        raise ValueError(f"Directory does not exist: {root}")
    resolved_root = root.resolve()
    collected: dict[str, bytes] = {}

    def onerror(error: OSError) -> None:
        raise error

    for parent, children, files in os.walk(root, followlinks=False, onerror=onerror):
        parent_path = Path(parent)
        install.inspect_path(parent_path.absolute())
        if not parent_path.resolve().is_relative_to(resolved_root):
            raise ValueError(f"Directory resolves outside root: {parent_path}")
        for child in children:
            child_path = parent_path / child
            install.inspect_path(child_path.absolute())
            if not child_path.resolve().is_relative_to(resolved_root):
                raise ValueError(f"Subdirectory resolves outside root: {child_path}")
        for filename in files:
            file_path = parent_path / filename
            install.inspect_path(file_path.absolute())
            if not file_path.is_file():
                raise ValueError(f"Expected regular file: {file_path}")
            if not file_path.resolve().is_relative_to(resolved_root):
                raise ValueError(f"File resolves outside root: {file_path}")
            rel = file_path.relative_to(root).as_posix()
            collected[rel] = file_path.read_bytes()
    return dict(sorted(collected.items()))


def _copy_safe_tree(src: Path, dest: Path) -> None:
    """Copy directory contents after rejecting links, reparse points, and path escapes."""
    files = _collect_safe_files(src)
    dest.mkdir(parents=True, exist_ok=True)
    for rel, data in files.items():
        target_file = dest / rel
        install.inspect_path(target_file.absolute())
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_bytes(data)


def materialize_candidate_source(
    source_root: Path,
    candidate_dir: Path,
    dest_dir: Path,
) -> tuple[str, Path]:
    """Overlay validated candidate inputs onto pinned source inputs in a clean git repo."""
    source_root = Path(source_root)
    candidate_dir = Path(candidate_dir)
    dest_dir = Path(dest_dir)

    install.inspect_path(source_root.absolute())
    install.inspect_path(candidate_dir.absolute())
    install.inspect_path(dest_dir.absolute())

    if not candidate_dir.is_dir():
        raise ValueError(f"Candidate directory does not exist: {candidate_dir}")
    if dest_dir.exists():
        raise FileExistsError(f"Candidate destination already exists: {dest_dir}")

    allowed_inputs = set(install.INPUTS)
    overrides = _collect_safe_files(candidate_dir)
    for rel in overrides:
        if rel not in allowed_inputs:
            raise ValueError(f"Candidate file is not a valid Remora source input: {rel}")

    _, base_files = install.source_inputs(source_root)
    merged = dict(base_files)
    merged.update(overrides)

    dest_dir.mkdir(parents=True, exist_ok=False)
    for rel in install.INPUTS:
        out_path = dest_dir / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(merged[rel])

    _init_git_repo(dest_dir)
    _commit_all(dest_dir, "Materialize candidate source")

    try:
        revision, _ = install.source_inputs(dest_dir)
        install.source_payload(dest_dir, profiles=["python"])
    except install.Conflict as error:
        raise ValueError(f"Invalid materialized candidate source {candidate_dir}: {error}") from error

    return revision, dest_dir


def apply_remora_routing(agents_md: Path) -> None:
    """Idempotently append the concise Remora workflow routing pointer to AGENTS.md."""
    agents_md = Path(agents_md)
    install.inspect_path(agents_md.absolute())

    if agents_md.exists():
        if not agents_md.is_file():
            raise ValueError(f"AGENTS.md path is not a regular file: {agents_md}")
        existing = agents_md.read_text(encoding="utf-8")
        if ROUTING_LINE in existing:
            return
        trimmed = existing.rstrip("\r\n")
        updated = f"{trimmed}\n\n{ROUTING_BLOCK}\n" if trimmed else f"{ROUTING_BLOCK}\n"
    else:
        agents_md.parent.mkdir(parents=True, exist_ok=True)
        updated = f"{ROUTING_BLOCK}\n"

    agents_md.write_bytes(updated.encode("utf-8"))


def _validate_output_location(output: Path, source_root: Path) -> None:
    install.inspect_path(output.absolute())
    install.inspect_path(source_root.absolute())

    resolved_output = output.resolve()
    resolved_source = source_root.resolve()
    work_root = (resolved_source / ".remora-work").resolve()

    if resolved_output == resolved_source or resolved_source.is_relative_to(resolved_output):
        raise ValueError(f"Output directory cannot be or contain source_root: {output}")

    if resolved_output.is_relative_to(resolved_source):
        if resolved_output == work_root or not resolved_output.is_relative_to(work_root):
            raise ValueError(
                f"Output inside repository must be strictly under .remora-work/: {output}"
            )

    if output.exists():
        raise FileExistsError(f"Output directory already exists: {output}")


def _map_candidates(arms: list[str], candidates: list[Path] | None) -> dict[str, Path]:
    candidate_arms = [arm for arm in arms if arm.startswith("arm_c_")]
    candidate_paths = [Path(path) for path in (candidates or ())]

    if not candidate_arms and candidate_paths:
        raise ValueError("Candidate directories provided without any 'arm_c_<name>' arm")

    by_name: dict[str, Path] = {}
    for path in candidate_paths:
        install.inspect_path(path.absolute())
        if not path.is_dir():
            raise ValueError(f"Candidate path is not a directory: {path}")
        if path.name in by_name:
            raise ValueError(f"Duplicate candidate directory name: {path.name}")
        by_name[path.name] = path

    mapping: dict[str, Path] = {}
    used_names: set[str] = set()
    for arm in candidate_arms:
        slug = arm.removeprefix("arm_c_")
        if slug in by_name:
            mapping[arm] = by_name[slug]
            used_names.add(slug)
        elif arm in by_name:
            mapping[arm] = by_name[arm]
            used_names.add(arm)
        else:
            raise ValueError(f"Missing --candidate directory matching arm {arm!r} (expected name {slug!r})")

    unused = sorted(set(by_name) - used_names)
    if unused:
        raise ValueError(f"Unused --candidate directories not matched by any arm_c_* arm: {unused}")

    return mapping


def _discover_challenges(
    source_root: Path,
    challenge_ids: list[str] | None,
) -> list[tuple[Path, bench_schema.ChallengeSpec]]:
    benchmarks_root = source_root / "evals" / "benchmarks"
    install.inspect_path(benchmarks_root.absolute())
    if not benchmarks_root.is_dir():
        raise ValueError(f"Benchmarks directory does not exist: {benchmarks_root}")

    discovered: dict[str, tuple[Path, bench_schema.ChallengeSpec]] = {}
    for entry in sorted(benchmarks_root.iterdir(), key=lambda item: item.name):
        if not entry.is_dir():
            continue
        spec = bench_schema.load_challenge(entry)
        if spec.id in discovered:
            raise ValueError(f"Duplicate challenge ID discovered: {spec.id}")
        discovered[spec.id] = (entry, spec)

    if challenge_ids is None:
        return [discovered[key] for key in sorted(discovered)]

    if not challenge_ids:
        raise ValueError("challenge_ids cannot be empty when specified")

    unknown = sorted(set(challenge_ids) - set(discovered))
    if unknown:
        raise ValueError(f"Unknown challenge ID(s): {unknown}")

    selected_ids = sorted(set(challenge_ids))
    return [discovered[cid] for cid in selected_ids]


def _render_antigravity_guide(output: Path, host: str, tasks: list[dict]) -> str:
    results_dir = (output / "results").resolve()
    tasks_json = (output / "tasks.json").resolve()
    lines = [
        "# Benchmark Trial Runbook",
        "",
        f"- Host: `{host}`",
        f"- Tasks manifest: `{tasks_json}`",
        f"- Recommended results directory: `{results_dir}`",
        "",
        "Run `python tools/bench_prepare.py park-bootstrap` before executing `arm_a_raw` trials,",
        "and `python tools/bench_prepare.py restore-bootstrap` after completing `arm_a_raw` trials.",
        "",
    ]
    for task in tasks:
        park_required = "Yes (park personal `remora-bootstrap` before starting)" if task["arm"] == "arm_a_raw" else "No"
        collect_cmd = (
            f'python tools/bench_run.py collect-manual --tasks "{tasks_json}" '
            f'--results "{results_dir}" --trial-id {task["trial_id"]} '
            f'--model "<model>" --surface-build "<build>" --wall-seconds <seconds> '
            f'--discovery-mode {"none" if task["arm"] == "arm_a_raw" else "implicit"} '
            f'--interventions 0'
        )
        lines.extend([
            f"## {task['trial_id']}",
            "",
            f"- Benchmark: `{task['benchmark_id']}` ({task['category']}, `{task['setup_mode']}`)",
            f"- Arm: `{task['arm']}` (repeat {task['repeat']})",
            f"- Target directory: `{task['target_dir']}`",
            f"- Park `remora-bootstrap`: {park_required}",
            "",
            "Prompt:",
            "",
            "```text",
            task["prompt"],
            "```",
            "",
            "Collect result after trial:",
            "",
            "```text",
            collect_cmd,
            "```",
            "",
        ])
    return "\n".join(lines)


def prepare_benchmarks(
    output: Path,
    host: str,
    arms: list[str],
    candidates: list[Path] | None = None,
    repeats: int = 1,
    challenge_ids: list[str] | None = None,
    source_root: Path = install.SOURCE_ROOT,
) -> list[dict]:
    """Prepare isolated benchmark workspaces and emit tasks.json and runbook metadata."""
    output = Path(output)
    source_root = Path(source_root)

    if host not in install.ENVIRONMENTS:
        raise ValueError(f"host: expected one of {install.ENVIRONMENTS}, got {host!r}")
    if type(repeats) is not int or repeats < 1:
        raise ValueError(f"repeats: expected a positive integer, got {repeats!r}")
    if not arms:
        raise ValueError("arms: expected at least one evaluation arm")

    validated_arms = [bench_schema.validate_arm(arm) for arm in arms]
    if len(set(validated_arms)) != len(validated_arms):
        raise ValueError(f"Duplicate arms requested: {validated_arms}")

    _validate_output_location(output, source_root)
    candidate_map = _map_candidates(validated_arms, candidates)
    challenges = _discover_challenges(source_root, challenge_ids)

    arm_sources: dict[str, tuple[str, Path]] = {}
    if "arm_b_current" in validated_arms:
        b_revision, _ = install.source_inputs(source_root)
        arm_sources["arm_b_current"] = (b_revision, source_root)

    output.mkdir(parents=True, exist_ok=False)
    for arm, candidate_dir in candidate_map.items():
        slug = arm.removeprefix("arm_c_")
        dest = output / "sources" / slug
        arm_sources[arm] = materialize_candidate_source(source_root, candidate_dir, dest)

    tasks: list[dict] = []
    for challenge_dir, spec in challenges:
        for arm in validated_arms:
            for repeat in range(1, repeats + 1):
                trial_id = f"{spec.id}__{arm}__r{repeat:02d}"
                target = output / "targets" / trial_id
                _copy_safe_tree(challenge_dir / "workspace", target)
                _init_git_repo(target)
                baseline_commit = _commit_all(target, "Initial benchmark baseline", allow_empty=True)

                expected_manifest: dict | None = None
                arm_revision: str | None = None
                arm_source_dir: str | None = None

                if arm != "arm_a_raw":
                    arm_revision, arm_root = arm_sources[arm]
                    arm_source_dir = str(arm_root.resolve())
                    _, payload = install.source_payload(arm_root, profiles=["python"])
                    expected_manifest = install.expected_manifest(
                        arm_revision,
                        payload,
                        [host],
                        profiles=["python"],
                    )
                    install.install(target, payload, expected_manifest, [])
                    apply_remora_routing(target / "AGENTS.md")
                    install.validate(target, expected_manifest)
                    baseline_commit = _commit_all(target, "Install Remora harness")

                if spec.setup_mode == "interrupted_state":
                    _copy_safe_tree(challenge_dir / "interrupted", target)

                before_snapshot = prepare_trials.snapshot(target)
                tasks.append({
                    "trial_id": trial_id,
                    "benchmark_id": spec.id,
                    "title": spec.title,
                    "category": spec.category,
                    "host": host,
                    "arm": arm,
                    "candidate_id": arm.removeprefix("arm_c_") if arm.startswith("arm_c_") else None,
                    "candidate_source_dir": arm_source_dir,
                    "source_revision": arm_revision,
                    "repeat": repeat,
                    "setup_mode": spec.setup_mode,
                    "timeout_seconds": spec.timeout_seconds,
                    "prompt": spec.prompt,
                    "target_dir": str(target.resolve()),
                    "baseline_commit": baseline_commit,
                    "visible_checks": list(spec.visible_checks),
                    "hidden_suite": spec.hidden_suite,
                    "challenge_dir": str(challenge_dir.resolve()),
                    "allowed_paths": list(spec.allowed_paths),
                    "forbidden_paths": list(spec.forbidden_paths),
                    "preserved_files": list(spec.preserved_files),
                    "expected_manifest": expected_manifest,
                    "before_snapshot": before_snapshot,
                })

    manifest_payload = {
        "schema_version": 1,
        "host": host,
        "arms": validated_arms,
        "repeats": repeats,
        "source_root": str(source_root.resolve()),
        "candidates": {
            arm: {
                "revision": arm_sources[arm][0],
                "source_dir": str(arm_sources[arm][1].resolve()),
            }
            for arm in validated_arms
            if arm != "arm_a_raw"
        },
        "tasks": tasks,
    }
    bench_schema.dump_json(output / "tasks.json", manifest_payload)

    guide_text = _render_antigravity_guide(output, host, tasks)
    (output / "antigravity-tasks.md").write_bytes(guide_text.encode("utf-8"))
    return tasks


def _hash_directory(root: Path) -> dict[str, str]:
    files = _collect_safe_files(root)
    return {rel: hashlib.sha256(data).hexdigest() for rel, data in files.items()}


def park_bootstrap(
    skills_dir: Path = DEFAULT_SKILLS_DIR,
    backup_dir: Path = DEFAULT_BACKUP_DIR,
) -> Path:
    """Safely park personal remora-bootstrap skill with SHA-256 verification manifest."""
    skills_dir = Path(skills_dir)
    backup_dir = Path(backup_dir)
    install.inspect_path(skills_dir.absolute())
    install.inspect_path(backup_dir.absolute())

    source = skills_dir / "remora-bootstrap"
    dest = backup_dir / "remora-bootstrap"
    manifest_path = backup_dir / PARKING_MANIFEST

    install.inspect_path(source.absolute())
    install.inspect_path(dest.absolute())
    install.inspect_path(manifest_path.absolute())

    if not source.is_dir():
        raise FileNotFoundError(f"Personal remora-bootstrap skill not found: {source}")
    if dest.exists() or manifest_path.exists():
        raise FileExistsError(f"Backup location already contains parked state: {backup_dir}")

    file_hashes = _hash_directory(source)
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(dest))

    verified_hashes = _hash_directory(dest)
    if verified_hashes != file_hashes:
        raise ValueError("Parked remora-bootstrap SHA-256 verification failed after move")

    bench_schema.dump_json(
        manifest_path,
        {
            "schema_version": 1,
            "skill_name": "remora-bootstrap",
            "source_dir": str(source.resolve()),
            "parked_dir": str(dest.resolve()),
            "files": file_hashes,
        },
    )
    return dest


def restore_bootstrap(
    skills_dir: Path = DEFAULT_SKILLS_DIR,
    backup_dir: Path = DEFAULT_BACKUP_DIR,
) -> Path:
    """Restore parked remora-bootstrap skill after verifying every file's SHA-256."""
    skills_dir = Path(skills_dir)
    backup_dir = Path(backup_dir)
    install.inspect_path(skills_dir.absolute())
    install.inspect_path(backup_dir.absolute())

    manifest_path = backup_dir / PARKING_MANIFEST
    parked = backup_dir / "remora-bootstrap"
    target = skills_dir / "remora-bootstrap"

    install.inspect_path(manifest_path.absolute())
    install.inspect_path(parked.absolute())
    install.inspect_path(target.absolute())

    if not manifest_path.is_file() or not parked.is_dir():
        raise FileNotFoundError(f"Parked remora-bootstrap backup not found in {backup_dir}")
    if target.exists():
        raise FileExistsError(f"Restore destination already exists: {target}")

    try:
        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8"),
            object_pairs_hook=install.unique_object,
        )
    except (install.Conflict, OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"Malformed parking manifest: {error}") from error

    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise ValueError("Malformed parking manifest: missing 'files' map")

    expected_hashes = manifest["files"]
    actual_hashes = _hash_directory(parked)
    if actual_hashes != expected_hashes:
        raise ValueError(
            "Parked remora-bootstrap integrity check failed: file inventory or SHA-256 mismatch"
        )

    skills_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(parked), str(target))

    restored_hashes = _hash_directory(target)
    if restored_hashes != expected_hashes:
        raise ValueError("Restored remora-bootstrap SHA-256 verification failed after move")

    manifest_path.unlink()
    try:
        backup_dir.rmdir()
    except OSError:
        pass
    return target


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    prep = subparsers.add_parser("prepare", help="prepare isolated benchmark targets")
    prep.add_argument("--output", type=Path, required=True, help="new output directory")
    prep.add_argument("--host", choices=install.ENVIRONMENTS, required=True)
    prep.add_argument("--arms", nargs="+", action="extend", required=True)
    prep.add_argument("--candidate", nargs="+", action="extend", type=Path, dest="candidates")
    prep.add_argument("--repeats", type=int, default=1)
    prep.add_argument("--challenge", nargs="+", action="extend", dest="challenges")
    prep.add_argument("--source", type=Path, default=install.SOURCE_ROOT)

    park = subparsers.add_parser("park-bootstrap", help="park personal remora-bootstrap skill")
    park.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS_DIR)
    park.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR)

    restore = subparsers.add_parser("restore-bootstrap", help="restore parked remora-bootstrap skill")
    restore.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS_DIR)
    restore.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR)

    return parser


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if raw_argv and raw_argv[0].startswith("-") and raw_argv[0] not in ("-h", "--help"):
        raw_argv = ["prepare", *raw_argv]

    parser = _build_parser()
    args = parser.parse_args(raw_argv)

    try:
        if args.command == "prepare":
            tasks = prepare_benchmarks(
                output=args.output,
                host=args.host,
                arms=args.arms,
                candidates=args.candidates,
                repeats=args.repeats,
                challenge_ids=args.challenges,
                source_root=args.source,
            )
            print(f"Prepared {len(tasks)} benchmark trial(s) in {args.output}")
            return 0
        if args.command == "park-bootstrap":
            parked = park_bootstrap(skills_dir=args.skills_dir, backup_dir=args.backup_dir)
            print(f"Parked remora-bootstrap to {parked}")
            return 0
        if args.command == "restore-bootstrap":
            restored = restore_bootstrap(skills_dir=args.skills_dir, backup_dir=args.backup_dir)
            print(f"Restored remora-bootstrap to {restored}")
            return 0
    except (ValueError, OSError, RuntimeError, install.Conflict) as error:
        print(f"Benchmark preparation error: {error}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    sys.exit(main())
