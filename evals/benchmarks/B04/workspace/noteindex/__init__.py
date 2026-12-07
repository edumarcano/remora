"""In-memory note storage and indexing package."""

from noteindex.indexer import NoteIndex
from noteindex.store import Note, NoteStore

__all__ = ["Note", "NoteIndex", "NoteStore"]
