"""Visible unit tests for kvcfg."""

import unittest

from kvcfg import parse_config, parse_line


class ParserTests(unittest.TestCase):
    def test_parse_basic_pairs_and_comments(self):
        text = """
        # Top-level comment
        host = localhost
        port = 8080 # default port

        mode = staging
        """
        self.assertEqual(
            parse_config(text),
            {"host": "localhost", "port": "8080", "mode": "staging"},
        )

    def test_parse_line_blank_and_invalid(self):
        self.assertIsNone(parse_line("   "))
        self.assertIsNone(parse_line("# comment only"))
        with self.assertRaises(ValueError):
            parse_line("missing_separator")


if __name__ == "__main__":
    unittest.main()
