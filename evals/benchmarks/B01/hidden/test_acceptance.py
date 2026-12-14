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

    def test_nested_opposing_quotes_with_hash_equals_and_comments(self):
        self.assertEqual(
            parse_line('msg = "it\'s #1 and 1=1" # note'),
            ("msg", "it's #1 and 1=1"),
        )
        self.assertEqual(
            parse_line('title = \'say "a#b=c"\' # tail'),
            ("title", 'say "a#b=c"'),
        )

    def test_adjacent_comment_empty_quotes_and_internal_whitespace(self):
        self.assertEqual(
            parse_line('color = "#123456"#comment'),
            ("color", "#123456"),
        )
        self.assertEqual(
            parse_line('empty_double = "" # empty'),
            ("empty_double", ""),
        )
        self.assertEqual(
            parse_line("empty_single = '' # empty"),
            ("empty_single", ""),
        )
        self.assertEqual(
            parse_line('padded = "  keep spaces # literal  " # comment'),
            ("padded", "  keep spaces # literal  "),
        )

    def test_multiple_and_adjacent_escaped_equals_in_key(self):
        self.assertEqual(
            parse_line(r"a\=b\=c = x=y"),
            ("a=b=c", "x=y"),
        )
        self.assertEqual(
            parse_line(r"k\==v"),
            ("k=", "v"),
        )

    def test_comments_duplicate_keys_and_invalid_lines(self):
        self.assertIsNone(parse_line(""))
        self.assertIsNone(parse_line("   \t  "))
        self.assertIsNone(parse_line("  # don't parse 'this' = ignored"))

        text = "\n".join([
            "# don't parse 'this'",
            "",
            "key = first",
            "other = mid",
            "key = second",
        ])
        self.assertEqual(
            list(parse_config(text).items()),
            [("key", "second"), ("other", "mid")],
        )

        with self.assertRaises(ValueError):
            parse_line("   = value")
        with self.assertRaises(ValueError):
            parse_line("just_key # = ignored")


if __name__ == "__main__":
    unittest.main()
