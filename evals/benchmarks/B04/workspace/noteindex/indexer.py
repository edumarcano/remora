"""Note indexing and query implementation."""

from typing import Sequence

from noteindex.store import Note, NoteStore


class NoteIndex:
    """Indexes notes by identifier and tag."""

    def __init__(self, store: NoteStore | None = None) -> None:
        self._store = store if store is not None else NoteStore()

    def add_note(
        self,
        note_id: str,
        title: str,
        body: str,
        tags: Sequence[str] = (),
    ) -> Note:
        note = Note(
            note_id=note_id,
            title=title,
            body=body,
            tags=tuple(tags),
        )
        return self._store.add(note)

    def get_note(self, note_id: str) -> Note | None:
        return self._store.get(note_id)

    def find_by_tag(self, tag: str) -> list[Note]:
        return [note for note in self._store.all() if tag in note.tags]
