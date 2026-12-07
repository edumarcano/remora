# jobflow

Local standard-library DAG job runner with JSON state persistence and a CLI entrypoint.

## Usage

```text
python -m jobflow.cli --plan plan.json --state-out state.json
```

Plan JSON contains a list of job definitions with `name`, optional `depends_on`, optional `fail_times` (number of initial attempts that raise `RuntimeError`, or `-1` to always fail), and optional `max_retries` (non-negative integer).
