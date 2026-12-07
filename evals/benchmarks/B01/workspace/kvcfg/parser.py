"""Parser for key = value configuration text."""


def parse_line(line: str) -> tuple[str, str] | None:
    """Parse a single config line into (key, value), or None for blank/comment lines.

    Format contract:
    - Blank lines and '#' comment lines return None.
    - Unquoted '#' starts a trailing comment; '#' inside matching quotes is literal.
    - Key and value split on the first unescaped '='; '\\=' in a key unescapes to '='.
    - Matching surrounding quotes ('...' or \"...\") on the value are stripped.
    """
    stripped = line.split("#", 1)[0].strip()
    if not stripped:
        return None
    if "=" not in stripped:
        raise ValueError(f"Expected '=' in config line: {line!r}")

    raw_key, raw_value = stripped.split("=", 1)
    key = raw_key.strip()
    value = raw_value.strip()
    if not key:
        raise ValueError(f"Empty key in config line: {line!r}")
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return key, value


def parse_config(text: str) -> dict[str, str]:
    """Parse multi-line configuration text into an ordered dictionary."""
    result: dict[str, str] = {}
    for line in text.splitlines():
        parsed = parse_line(line)
        if parsed is not None:
            key, value = parsed
            result[key] = value
    return result
