"""Data models for jobflow."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class JobSpec:
    """Specification for a single job in a dependency graph."""

    name: str
    depends_on: tuple[str, ...] = ()
    action: Callable[[], None] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("JobSpec.name must be a non-empty string")
