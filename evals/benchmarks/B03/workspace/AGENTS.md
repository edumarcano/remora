# jobflow project instructions

`jobflow` is a Python 3.11+ standard-library DAG job runner and CLI.

## Invariants

- Use only the Python standard library.
- Keep `JobSpec`, `JobRecord`, `RunState`, `topological_order`, `run_jobs`, and `main` as the package's public interface.
- Validate the full dependency graph (including cycles and retry bounds) before executing any job action.
- Keep `README.md` and `AGENTS.md` unchanged.

## Verification

Run the test suite from the repository root:

```text
python -m unittest discover -s tests
```
