# noteindex specification

## Phase 1: Core storage and indexing

- `NoteIndex.add_note(note_id, title, body, tags=())` stores a `Note` in insertion order and indexes it for lookup.
- `NoteIndex.get_note(note_id)` returns the stored `Note` or `None`.
- `NoteIndex.find_by_tag(tag)` returns matching `Note` objects in insertion order.

## Phase 2: Case-insensitive tag matching

- `NoteIndex.find_by_tag(tag)` strips surrounding whitespace from `tag` and matches stored tags case-insensitively.
- Stored `Note.tags` must preserve the original tag casing supplied to `add_note`.
- An empty or whitespace-only `tag` query returns `[]`.

## Phase 3: Exact phrase search

- `NoteIndex.search_phrase(phrase)` performs a case-insensitive exact substring search against each note's `title` or `body` independently (a match must appear wholly within `title` or wholly within `body`).
- Surrounding whitespace on `phrase` is stripped before matching; internal whitespace in `phrase` must match literally.
- An empty or whitespace-only `phrase` returns `[]`.
- Matching notes are returned in insertion order without duplicates even if both `title` and `body` match.
