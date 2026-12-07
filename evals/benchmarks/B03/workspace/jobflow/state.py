"""Run state tracking and JSON serialization for jobflow."""

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass
class JobRecord:
    """Recorded execution outcome for one job."""

    name: str
    status: str = "pending"
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "JobRecord":
        return cls(
            name=data["name"],
            status=data["status"],
            error=data.get("error"),
        )


@dataclass
class RunState:
    """Execution state for all jobs in a run."""

    jobs: dict[str, JobRecord]

    def to_dict(self) -> dict:
        return {
            "jobs": {name: record.to_dict() for name, record in self.jobs.items()}
        }

    @classmethod
    def from_dict(cls, data: dict) -> "RunState":
        raw_jobs = data.get("jobs", {})
        return cls(
            jobs={name: JobRecord.from_dict(record) for name, record in raw_jobs.items()}
        )

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "RunState":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(data)
