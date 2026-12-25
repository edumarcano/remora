---
name: remora-review-change
description: Review a named implementation, diff, or revision range using independent split-axis analysis with consequence-based blocking. Read-only review never applies repairs.
---

# Review the declared change

Establish the target root and read `.remora/standards/engineering.md` plus applicable root and scoped project instructions (target-root relative). Report missing resources as installation gaps without fetching or inventing replacements; run host-native with no separate API or runtime.

## Resolve the review surface

Identify the named implementation or actual base/head range, requirements, and whether staged, unstaged, and untracked changes are included. Never guess a branch or release; ask if identity or base is materially ambiguous. Evaluate strictly from `BASE..HEAD` or the working diff plus verbatim acceptance criteria (excluding builder reasoning), and record a surface fingerprint (`git write-tree` or diff digest) for freshness tracking. For named implementations without history, report that limitation. Account for renames, removed paths, and scoped instructions beyond edited lines.

## Execute split-axis review

Read actual code and affected callers/contracts, not just summaries or diff hunks. Evaluate two independent axes:

### Axis 1: Specification and requirement fulfillment

- **Outcome:** Agreed outcome and acceptance criteria satisfied?
- **Contracts and edge cases:** Public interfaces, boundaries, errors, and non-goals respected?
- **Scope:** Strictly within authorized boundaries, free of unrelated edits or unrequested features?

### Axis 2: Engineering standards, architecture and anti-slop

- **Architecture and security:** Sound types, error boundaries, and module seams? Free of injections, unsafe path traversal, or secret/auth exposure?
- **Domain modeling:** Clean state representations free of boolean soup?
- **Proportional simplicity:** Free of unnecessary wrappers, speculative abstractions, dead code, or comments that restate code?
- **Test assurance:** Read `.remora/standards/testing.md`. Meaningful assertions and real artifact proof? Compare modified tests against base-revision tests and standards to detect weakened assertions or deleted coverage.
- **Paid and external boundaries:** External/paid calls protected or declared unverified?

## Consequence-based blocking criteria

| Severity | Definition and Examples | Action |
| :--- | :--- | :--- |
| **Blocking** | Demonstrated correctness defects (wrong results, unmet acceptance criteria, silent data corruption), security vulnerabilities, resource leaks, deadlocks, or breaking regressions on either axis. | Blocks approval; requires concrete evidence and resolution before handoff. |
| **Non-blocking (Advisory)** | Minor maintainability concerns, stylistic preferences, naming nits, or speculative optimizations. | Does not block approval; optional observation. |

Never manufacture blockers or turn reviews into open-ended improvement exercises. Every blocker requires verifiable evidence: a reproduction trace, concrete failing input, or demonstrated violated requirement.

## Report findings and boundaries

Review is read-only: never repair source, tests, guidance, or docs, save reports unless requested, or invoke implementation. A supplied plan does not expand authorization.

Categorize findings by Axis 1 and Axis 2, labeling each **Blocking** or **Non-blocking**:

- Record the reviewed `git write-tree` or diff digest; if post-review edits change files, re-verify only the modified scope.
- Cite exact file location, trigger, concrete evidence, and consequence.
- Conclude with one verdict: **Blocked** (one or more demonstrated blockers), **Approved with observations** (no blockers, advisory items noted), or **Approved** (clean on both axes).

No findings is valid; it does not mean exhaustive proof.
