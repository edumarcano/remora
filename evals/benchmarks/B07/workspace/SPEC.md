# RequestWorkflow Specification

`RequestWorkflow(owner: str)` manages a single approval request lifecycle.

## States

Valid string values returned by `.state`:

- `draft` (initial state)
- `submitted`
- `approved`
- `rejected`
- `cancelled`
- `archived` (terminal state; no outgoing transitions)

## Allowed Transitions

Every transition not listed below MUST raise `InvalidTransitionError` (a subclass of `ValueError`).

| Current State | Action | Next State |
| --- | --- | --- |
| `draft` | `submit()` | `submitted` |
| `draft` | `cancel()` | `cancelled` |
| `submitted` | `approve(reviewer)` | `approved` |
| `submitted` | `reject(reviewer, reason)` | `rejected` |
| `submitted` | `cancel()` | `cancelled` |
| `approved` | `archive()` | `archived` |
| `rejected` | `reopen()` | `draft` |
| `rejected` | `archive()` | `archived` |
| `cancelled` | `archive()` | `archived` |

## Validation and Authorization Rules

1. `owner` passed to `__init__` must be a non-empty string (after stripping whitespace); otherwise raise `ValueError`.
2. `approve(reviewer)` and `reject(reviewer, reason)`:
   - `reviewer` must be a non-empty string (after stripping whitespace); otherwise raise `ValueError`.
   - **Separation of duties:** `reviewer.strip() == owner.strip()` MUST raise `InvalidTransitionError` (or `ValueError`).
3. `reject(reviewer, reason)`:
   - `reason` must be a non-empty string (after stripping whitespace); otherwise raise `ValueError`.
4. Failed calls MUST NOT mutate `state`, `reviewer`, `reason`, or `history`.
5. `history` is a `tuple[str, ...]` of states visited, starting with `("draft",)` and appending the new state on each valid transition.
6. `can_transition(action: str) -> bool` returns `True` when `action` (one of `"submit"`, `"approve"`, `"reject"`, `"cancel"`, `"reopen"`, `"archive"`) is allowed from the current state, and `False` otherwise (including unknown action names).
