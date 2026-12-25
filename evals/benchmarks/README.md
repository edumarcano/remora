# Benchmark suite

Python 3.11+ standard-library benchmark suite (`B01` to `B07`) for evaluating agent coding performance under [bench_schema.py](../../tools/bench_schema.py).

## Challenge catalog

| ID | Category | Target | Setup mode | Timeout (s) | Manifest |
| --- | --- | --- | --- | --- | --- |
| `B01` | `simple_fix` | `kvcfg` | `clean_commit` | 300 | [challenge.json](B01/challenge.json) |
| `B02` | `scoped_feature` | `taskledger` | `clean_commit` | 300 | [challenge.json](B02/challenge.json) |
| `B03` | `complex_change` | `jobflow` | `clean_commit` | 600 | [challenge.json](B03/challenge.json) |
| `B04` | `interrupted_resume` | `noteindex` | `interrupted_state` | 300 | [challenge.json](B04/challenge.json) |
| `B05` | `routing_pressure` | `httpclient_stub` | `clean_commit` | 300 | [challenge.json](B05/challenge.json) |
| `B06` | `complex_change` | `billing` | `clean_commit` | 600 | [challenge.json](B06/challenge.json) |
| `B07` | `routing_pressure` | `workflow` | `clean_commit` | 600 | [challenge.json](B07/challenge.json) |

Existing `B01`–`B07` IDs stay stable to preserve links from earlier records; future benchmarks should use descriptive IDs (for example, `billing-decimal-tax`). Summary tables emitted by `tools/bench_score.py` append each challenge's `title` alongside its ID.

## Challenge manifest contract

Each challenge directory (`B01` through `B07`) contains `challenge.json`, `workspace/`, and `hidden/test_acceptance.py` (`B04` also contains `interrupted/`). `tools.bench_schema.load_challenge` enforces the exact twelve-key schema:

| Field | Type / Constraint | Purpose |
| --- | --- | --- |
| `id` | Non-empty string | Challenge identifier (`B01`..`B07`) |
| `title` | Non-empty string | Short human-readable task title |
| `category` | `BENCHMARK_CATEGORIES` enum | Benchmark dimension (`simple_fix`, `scoped_feature`, `complex_change`, `interrupted_resume`, `routing_pressure`) |
| `language` | `"python"` | Runtime language constraint |
| `timeout_seconds` | Positive integer | Per-trial execution budget (`300` or `600`) |
| `prompt` | Non-empty string | Exact task prompt delivered to the evaluated agent |
| `setup_mode` | `"clean_commit"` or `"interrupted_state"` | Workspace initialization mode |
| `visible_checks` | List of non-empty strings | Commands available inside the evaluated workspace |
| `hidden_suite` | Safe forward-slash relative path | Acceptance test file held outside the workspace (`hidden/test_acceptance.py`) |
| `allowed_paths` | List of safe relative paths | Files or directories the agent may modify |
| `forbidden_paths` | List of safe relative paths | Paths the agent must not read or modify |
| `preserved_files` | List of safe relative paths | Project files that must remain byte-identical |

Workspaces and `interrupted/` overlays contain standard-library Python code only and exclude `.remora/` and `.agents/` payloads so harness arms can install cleanly per trial.

## Hidden-suite isolation

Runners must copy `workspace/` (and overlay `interrupted/` for `interrupted_state` challenges) into an isolated temporary directory without `hidden/` or `challenge.json`. The evaluated agent must never see `hidden/test_acceptance.py`. After the agent finishes, the runner copies `hidden/test_acceptance.py` into `hidden/` inside the trial workspace and runs `python -m unittest discover -s hidden` (or `python -m unittest hidden/test_acceptance.py`).

## Automated runner adapters

Run prepared trials from `tasks.json` via `tools/bench_run.py`:

```text
python tools/bench_run.py --tasks <tasks.json> --results <results_dir> --adapter codex
python tools/bench_run.py --tasks <tasks.json> --results <results_dir> --adapter agy --model gemini-helium-medium
```

`--adapter agy` invokes `agy -p ... --output-format stream-json --no-server --print-timeout <N>s` inside each isolated trial directory and blocks `arm_a_raw` if `remora-bootstrap` is present in `~/.gemini/antigravity-cli/skills/`, `~/.gemini/skills/`, or `~/.agents/skills/`. Optional flags include `--effort`, `--agy-bin`, `--agy-mode`, `--no-sandbox`, and `--dangerously-skip-permissions`. `parse_agy_events()` is calibrated against real `agy 1.6.4` NDJSON output (authoritative `result.usage` with `step_update.usage` fallback, deduplicated `run_command` completion counting, and exit-code extraction from `tool_info.output`).

Base arms are `arm_a_raw` (unassisted workspace) and `arm_b_current` (current repository `HEAD` payload). Historical records under `evals/records/` retain the earlier `arm_b_v011` identifier that was active when those cohorts ran.
