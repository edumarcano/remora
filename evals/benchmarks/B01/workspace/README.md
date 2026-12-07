# kvcfg

Minimal standard-library parser for `key = value` configuration files.

## Format rules

- Blank lines and `#` comment lines are ignored.
- Unquoted `#` begins an inline comment to the end of the line.
- `#` and `=` inside matching single (`'...'`) or double (`"..."`) quotes are literal characters.
- Key and value are separated by the first unescaped `=`. Escaped `\=` inside a key represents a literal `=`.
- Lines without a valid separator raise `ValueError`.
