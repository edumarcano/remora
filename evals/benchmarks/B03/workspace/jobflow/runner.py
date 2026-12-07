"""DAG job execution engine for jobflow."""

from pathlib import Path
from typing import Sequence

from jobflow.graph import topological_order
from jobflow.models import JobSpec
from jobflow.state import JobRecord, RunState


def run_jobs(jobs: Sequence[JobSpec], state_path: Path | None = None) -> RunState:
    """Execute jobs in topological order and return the final RunState."""
    ordered = topological_order(jobs)
    records = {job.name: JobRecord(name=job.name) for job in jobs}
    state = RunState(jobs=records)

    for job in ordered:
        record = records[job.name]
        try:
            if job.action is not None:
                job.action()
            record.status = "succeeded"
            record.error = None
        except Exception as exc:
            record.status = "failed"
            record.error = str(exc)

    if state_path is not None:
        state.save(state_path)
    return state
