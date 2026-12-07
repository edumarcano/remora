"""Dependency graph ordering and validation for jobflow."""

from collections import deque
from typing import Sequence

from jobflow.models import JobSpec


class CycleError(ValueError):
    """Raised when a job dependency graph contains a cycle."""


def topological_order(jobs: Sequence[JobSpec]) -> list[JobSpec]:
    """Return jobs in valid execution order; raises ValueError on unknown deps."""
    by_name: dict[str, JobSpec] = {}
    for job in jobs:
        if job.name in by_name:
            raise ValueError(f"Duplicate job name: {job.name}")
        by_name[job.name] = job

    in_degree: dict[str, int] = {job.name: 0 for job in jobs}
    dependents: dict[str, list[str]] = {job.name: [] for job in jobs}
    for job in jobs:
        for dep in job.depends_on:
            if dep not in by_name:
                raise ValueError(f"Job {job.name!r} depends on unknown job {dep!r}")
            in_degree[job.name] += 1
            dependents[dep].append(job.name)

    queue = deque(job.name for job in jobs if in_degree[job.name] == 0)
    ordered: list[JobSpec] = []
    while queue:
        current = queue.popleft()
        ordered.append(by_name[current])
        for child in dependents[current]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)
    return ordered
