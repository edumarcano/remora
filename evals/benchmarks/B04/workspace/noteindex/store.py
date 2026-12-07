"""Storage primitives for noteindex."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Note:
    """Stored note record preserving original tag casing."""

    note_id: str
    title: str
    body: str
    tags: tuple[str, ...] = ()


class NoteStore:
    """In-memory insertion-ordered note store."""

    def __init__(self) -> None:
        self._notes: dict[str, Note] = {}

    def add(self, note: Note) -> Note:
        self._notes[note.note_id] = note
        return note

    def get(self, note_id: str) -> Note | None:
        return self._notes.get(note_id)

    def all(self) -> list[Note]:
        return list(self._notes.values())
