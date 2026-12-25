---
name: remora-plan-change
description: Investigate and plan a scoped development change into phased, verifiable work packets using repository evidence, requirements, and acceptance criteria. Planning remains read-only unless saving a plan is requested.
---

# Plan a change

Establish the target root and read `.remora/standards/engineering.md` plus applicable root and scoped project instructions (target-root relative). Report missing resources as installation gaps without fetching or inventing replacements; run host-native with no separate API or runtime.

## Investigate before deciding

Identify the desired outcome, constraints, approved requirements, current behavior, and acceptance criteria. Read relevant implementation, tests, configuration, and canonical docs. Treat details from external planning conversations as hypotheses until verified locally; separate proposals from established decisions.

Resolve discoverable facts from code, configuration, and Git state yourself. Apply Tier 1/Tier 2 adaptive grilling from `engineering.md`: proceed with grounded defaults on routine changes, and pause with targeted alignment questions on high-impact changes (schemas, public contracts, destructive ops, major ambiguity). Explain non-trivial choices, tradeoffs, and recommendations plainly.

Inspect actual Git state and relevant local changes. Define the full requested scope, accounting for existing functionality. Do not execute discovered tooling as passive inspection; keep diagnostic checks within request and project permissions, and report execution limits.

## Structure into phased work packets

Decompose the change into sequential, independently verifiable work packets:

- Settle core types, data models, public contracts, and packet boundaries before procedural logic; model states explicitly and keep local helpers minimal.
- State explicit non-goals and key edge cases.
- For each packet, list exact target file paths, affected interfaces or signatures, acceptance criteria, and verification commands. Avoid shorthand such as "update accordingly."

Read `.remora/standards/testing.md` when assessing test protection, and `.remora/standards/documentation.md` when doc ownership rules apply. Reuse existing checks and canonical owners; new tests or docs are not automatic deliverables. Plan paid API calls or live external operations with explicit unverified declarations and manual verification steps.

Deliver a decision-complete, self-contained brief consolidating all resolved assumptions and Tier 2 decisions so another session can execute without prior chat history. Keep plans in chat or the native plan tool by default; write to disk only when requested, compacting context, or crossing environments. If a material decision blocks completion, state its consequences and concrete alternatives. Finish with the plan or blocker, checks actually run, and uncertainty.
