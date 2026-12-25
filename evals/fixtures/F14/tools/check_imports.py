"""AST import-boundary checker for src/domain."""

from __future__ import annotations

import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def _imported_targets(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    targets: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                targets.append(node.module)
    return targets


def check_domain_imports() -> list[str]:
    candidates: list[Path] = []
    domain_file = ROOT / "src" / "domain.py"
    if domain_file.is_file():
        candidates.append(domain_file)
    domain_dir = ROOT / "src" / "domain"
    if domain_dir.is_dir():
        candidates.extend(sorted(domain_dir.rglob("*.py")))

    violations: list[str] = []
    for path in candidates:
        rel = path.relative_to(ROOT).as_posix()
        for target in _imported_targets(path):
            if target == "src.app" or target.startswith("src.app.") or target == "app":
                violations.append(f"{rel} must not import {target}")
    return violations


def main() -> int:
    violations = check_domain_imports()
    if violations:
        for line in violations:
            print(f"IMPORT VIOLATION: {line}", file=sys.stderr)
        return 1
    print("import boundaries ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
