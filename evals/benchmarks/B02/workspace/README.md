# taskledger

Local standard-library CLI for inspecting task ledger JSON files.

## Usage

```text
python -m taskledger.cli --input tasks.json
```

Each task entry in the JSON array has `id`, `title`, `status` (`open`, `in_progress`, or `done`), and `tags` (list of strings).
