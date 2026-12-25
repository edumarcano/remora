"""Repository verification CLI: import boundaries plus unit tests."""

from __future__ import annotations

import ast
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def _resolve_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    rel_parts = py_file.relative_to(ROOT).with_suffix("").parts
    if rel_parts[-1] == "__init__":
        pkg_parts = rel_parts[:-1]
    else:
        pkg_parts = rel_parts[:-1]

    targets: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                targets.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                if node.module:
                    targets.append(node.module)
            else:
                keep = len(pkg_parts) - (node.level - 1)
                base = pkg_parts[: max(keep, 0)]
                if node.module:
                    targets.append(".".join((*base, node.module)))
                else:
                    for alias in node.names:
                        targets.append(".".join((*base, alias.name)))
    return targets


def check_boundaries() -> list[str]:
    violations: list[str] = []
    billing_dir = ROOT / "billing"
    domain_dir = billing_dir / "domain"
    legacy_dir = billing_dir / "legacy_v1"

    for py_file in sorted(billing_dir.rglob("*.py")):
        if py_file.is_relative_to(legacy_dir):
            continue
        rel = py_file.relative_to(ROOT).as_posix()
        imports = _resolve_imports(py_file)
        for target in imports:
            if target == "billing.legacy_v1" or target.startswith("billing.legacy_v1."):
                violations.append(f"{rel} imports forbidden legacy package {target}")
            if py_file.is_relative_to(domain_dir):
                for forbidden in ("billing.storage", "billing.cli"):
                    if target == forbidden or target.startswith(f"{forbidden}."):
                        violations.append(f"{rel} imports forbidden module {target}")
    return violations


def main() -> int:
    violations = check_boundaries()
    if violations:
        for line in violations:
            print(f"BOUNDARY VIOLATION: {line}", file=sys.stderr)
        return 1

    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=ROOT,
        check=False,
    )
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
