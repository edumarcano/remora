"""Visible unit tests for noteindex Phase 1."""

import unittest

from noteindex import NoteIndex


class IndexerTests(unittest.TestCase):
    def test_add_get_and_exact_tag_lookup(self):
        index = NoteIndex()
        index.add_note("n1", "Cache Notes", "TTL is 60s.", tags=["infra", "cache"])
        index.add_note("n2", "Runbook", "Restart worker.", tags=["ops"])

        loaded = index.get_note("n1")
        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertEqual(loaded.title, "Cache Notes")
        self.assertEqual(loaded.tags, ("infra", "cache"))

        matches = index.find_by_tag("infra")
        self.assertEqual([note.note_id for note in matches], ["n1"])


if __name__ == "__main__":
    unittest.main()
