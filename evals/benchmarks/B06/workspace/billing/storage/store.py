"""Simple JSON file-backed invoice storage."""

from __future__ import annotations

import json
from pathlib import Path


class InvoiceStore:
    """Store and retrieve serialized invoice totals in a JSON file."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def _read_all(self) -> dict[str, dict[str, str]]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, invoice_id: str, totals: dict[str, str]) -> None:
        if not isinstance(invoice_id, str) or not invoice_id.strip():
            raise ValueError("invoice_id must be a non-empty string")
        records = self._read_all()
        records[invoice_id] = dict(totals)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def load(self, invoice_id: str) -> dict[str, str]:
        records = self._read_all()
        if invoice_id not in records:
            raise KeyError(f"Unknown invoice: {invoice_id}")
        return dict(records[invoice_id])
