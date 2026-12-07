"""CLI entrypoint for jobflow."""

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from jobflow.models import JobSpec
from jobflow.runner import run_jobs


def _make_action(name: str, fail_times: int):
    remaining = {"count": fail_times}

    def action() -> None:
        if remaining["count"] < 0 or remaining["count"] > 0:
            if remaining["count"] > 0:
                remaining["count"] -= 1
            raise RuntimeError(f"Job {name} failed")

    return action


def load_plan(path: Path) -> list[JobSpec]:
    """Load job definitions from a JSON plan file."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Plan file must contain a JSON array")
    jobs: list[JobSpec] = []
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("Each job entry must be a JSON object")
        name = entry["name"]
        depends_on = tuple(entry.get("depends_on", ()))
        fail_times = int(entry.get("fail_times", 0))
        jobs.append(
            JobSpec(
                name=name,
                depends_on=depends_on,
                action=_make_action(name, fail_times),
            )
        )
    return jobs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobflow")
    parser.add_argument("--plan", required=True, type=Path, help="Path to plan JSON")
    parser.add_argument("--state-out", type=Path, default=None, help="Optional output state JSON")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        jobs = load_plan(args.plan)
        state = run_jobs(jobs, state_path=args.state_out)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    for name, record in state.jobs.items():
        print(f"{name}: {record.status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
