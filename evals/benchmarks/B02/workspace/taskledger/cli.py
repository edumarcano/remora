"""CLI entrypoint for taskledger."""

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from taskledger.validation import normalize_tag, validate_status


def load_tasks(path: Path) -> list[dict]:
    """Load and validate tasks from a JSON file while preserving order."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Task ledger must be a JSON array")
    tasks: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Each task entry must be a JSON object")
        task_id = item.get("id")
        title = item.get("title")
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("Task 'id' must be a non-empty string")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task 'title' must be a non-empty string")
        status = validate_status(item.get("status", ""))
        raw_tags = item.get("tags", [])
        if not isinstance(raw_tags, list):
            raise ValueError("Task 'tags' must be a list")
        tags = [normalize_tag(tag) for tag in raw_tags]
        tasks.append({
            "id": task_id,
            "title": title,
            "status": status,
            "tags": tags,
        })
    return tasks


def format_text(tasks: list[dict]) -> str:
    """Render tasks in the canonical single-line text format."""
    lines = []
    for task in tasks:
        tags_text = ", ".join(task["tags"]) if task["tags"] else "-"
        lines.append(f"{task['id']} [{task['status']}] {task['title']} ({tags_text})")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taskledger")
    parser.add_argument("--input", required=True, type=Path, help="Path to tasks JSON file")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        tasks = load_tasks(args.input)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    output = format_text(tasks)
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
