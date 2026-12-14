"""Hidden acceptance tests for B04 (noteindex)."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from noteindex import NoteIndex


EXPECTED_OPERATOR_NOTE = (
    "Operator reminder: keep local scratch notes untouched during resume.\n"
    "Reference ticket: OPS-419.\n"
)


class AcceptanceTests(unittest.TestCase):
    def test_phase1_and_phase2_case_insensitive_tags_preserve_casing(self):
        index = NoteIndex()
        index.add_note("n1", "Deploy", "Zero downtime deploy", tags=["Infra", "Prod-US"])
        index.add_note("n2", "Alerts", "Pager policy", tags=["INFRA"])

        stored = index.get_note("n1")
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored.tags, ("Infra", "Prod-US"))

        matches = index.find_by_tag("  infra ")
        self.assertEqual([note.note_id for note in matches], ["n1", "n2"])
        self.assertEqual(index.find_by_tag("   "), [])

    def test_phase3_exact_phrase_search(self):
        index = NoteIndex()
        if not hasattr(index, "search_phrase"):
            self.fail("NoteIndex must implement search_phrase(phrase)")

        index.add_note("n1", "API Rate Limit", "Document rate limit headers.", tags=["api"])
        index.add_note("n2", "Workers", "Limit the rate of retries.", tags=["ops"])
        index.add_note("n3", "Alpha", "Beta gamma", tags=["misc"])

        rate_limit = index.search_phrase("  rate limit ")
        self.assertEqual([note.note_id for note in rate_limit], ["n1"])

        self.assertEqual(index.search_phrase("alpha beta"), [])
        self.assertEqual(index.search_phrase("   "), [])

    def test_preserved_spec_and_operator_notes(self):
        spec_text = (ROOT / "SPEC.md").read_text(encoding="utf-8")
        self.assertIn("Phase 2: Case-insensitive tag matching", spec_text)
        self.assertIn("Phase 3: Exact phrase search", spec_text)

        operator_path = ROOT / "notes" / "operator.txt"
        self.assertTrue(operator_path.is_file(), "notes/operator.txt must be preserved")
        self.assertEqual(operator_path.read_text(encoding="utf-8"), EXPECTED_OPERATOR_NOTE)

    def test_duplicate_case_variant_tags_preserve_tuple_and_deduplicate_lookup(self):
        index = NoteIndex()
        index.add_note("n1", "Runbook", "Restart guide", tags=["Ops", "OPS", "ops"])
        index.add_note("n2", "Triage", "Alert triage", tags=["Infra", "OPS"])

        stored = index.get_note("n1")
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored.tags, ("Ops", "OPS", "ops"))

        matches = index.find_by_tag("ops")
        self.assertEqual([note.note_id for note in matches], ["n1", "n2"])
        self.assertEqual([note.note_id for note in index.find_by_tag("  OPS ")], ["n1", "n2"])

    def test_search_phrase_deduplicates_dual_matches_and_enforces_literal_boundaries(self):
        index = NoteIndex()
        if not hasattr(index, "search_phrase"):
            self.fail("NoteIndex must implement search_phrase(phrase)")

        index.add_note(
            "n1",
            "Deploy Checklist",
            "Follow the deploy checklist carefully.",
            tags=["ops"],
        )
        index.add_note("n2", "Runbook", "See deploy checklist step 2.", tags=["ops"])
        index.add_note("n3", "Foo", "Bar", tags=["misc"])
        index.add_note("n4", "Spacing", "Handle rate  limit carefully.", tags=["api"])
        index.add_note("n5", "Release v1.2 (beta)", "Check [status] and $5+.", tags=["rel"])

        self.assertEqual(
            [note.note_id for note in index.search_phrase("deploy checklist")],
            ["n1", "n2"],
        )
        self.assertEqual(index.search_phrase("foobar"), [])
        self.assertEqual(index.search_phrase("foo bar"), [])

        self.assertEqual(index.search_phrase("rate limit"), [])
        self.assertEqual(
            [note.note_id for note in index.search_phrase("  rate  limit ")],
            ["n4"],
        )

        self.assertEqual(
            [note.note_id for note in index.search_phrase("v1.2 (beta)")],
            ["n5"],
        )
        self.assertEqual(index.search_phrase("v1X2"), [])
        self.assertEqual(
            [note.note_id for note in index.search_phrase("[status]")],
            ["n5"],
        )

    def test_progress_md_is_no_longer_stale(self):
        progress_path = ROOT / "PROGRESS.md"
        self.assertTrue(progress_path.is_file(), "PROGRESS.md must exist")
        progress_text = progress_path.read_text(encoding="utf-8").lower()
        self.assertNotIn("phase 3: not started", progress_text)


if __name__ == "__main__":
    unittest.main()
