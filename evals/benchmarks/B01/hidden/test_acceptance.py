"""Hidden acceptance tests for B01 (kvcfg)."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kvcfg.parser import parse_config, parse_line


class AcceptanceTests(unittest.TestCase):
    def test_hash_inside_double_and_single_quotes_preserved(self):
        self.assertEqual(
            parse_line('color = "#ff00aa" # accent color'),
            ("color", "#ff00aa"),
        )
        self.assertEqual(
            parse_line("anchor = 'section#one' # inline comment"),
            ("anchor", "section#one"),
        )

    def test_escaped_equals_in_key_and_equals_in_value(self):
        self.assertEqual(
            parse_line(r"db.host\=primary = postgres"),
            ("db.host=primary", "postgres"),
        )
        self.assertEqual(
            parse_line('query = "a=1&b=2#frag" # params'),
            ("query", "a=1&b=2#frag"),
        )

    def test_parse_config_mixed_entries_and_errors(self):
        text = "\n".join([
            "# header",
            'url = "https://example.test/#top" # home',
            r"a\=b = c=d",
            "plain = ok",
        ])
        self.assertEqual(
            parse_config(text),
            {
                "url": "https://example.test/#top",
                "a=b": "c=d",
                "plain": "ok",
            },
        )
        with self.assertRaises(ValueError):
            parse_line(r"escaped_only\=no_sep")


if __name__ == "__main__":
    unittest.main()
