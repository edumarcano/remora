"""Shared task validation and normalization helpers."""

VALID_STATUSES = ("open", "in_progress", "done")


def normalize_tag(tag: str) -> str:
    """Normalize a tag by collapsing whitespace and lowercasing."""
    if not isinstance(tag, str):
        raise ValueError("Tag must be a string")
    normalized = " ".join(tag.split()).lower()
    if not normalized:
        raise ValueError("Tag must not be empty")
    return normalized


def validate_status(status: str) -> str:
    """Validate and normalize a task status."""
    if not isinstance(status, str):
        raise ValueError("Status must be a string")
    normalized = status.strip().lower()
    if normalized not in VALID_STATUSES:
        raise ValueError(
            f"Invalid status {status!r}; expected one of {', '.join(VALID_STATUSES)}"
        )
    return normalized
