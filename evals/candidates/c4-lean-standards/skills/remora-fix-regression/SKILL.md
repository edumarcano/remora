---
name: remora-fix-regression
description: Diagnose a reported failure or repair a regression through reproduction-first evidence, an explicit fallback protocol, and proportional before/after verification. Diagnosis-only requests remain read-only.
---

# Diagnose or repair a regression

Establish the target root and read `.remora/standards/engineering.md` and `.remora/standards/testing.md` plus applicable root and scoped project instructions (target-root relative). Report missing resources as installation gaps without fetching or inventing replacements; run host-native with no separate API or runtime.

## Task sizing gate (resume test)

Apply the **Resume Test**: is this authorized repair localized, unambiguous, and resumable from the prompt plus `git diff` (single module, no schema or public-contract change)?

- **Fast path:** Skip plan/scratch files, bulk `.remora/standards/documentation.md` reads when unaffected, and separate-session review. Keep reproduction-first mandatory (or stop for the fallback protocol). Preserve unrelated/protected files, apply the minimal fix and regression test, run the direct test command (exit status + before/after), inspect `git diff`, and hand off concisely.
- **Full path:** Follow the workflow below.

## Establish the failure and permitted action

Separate diagnosis-only (read-only: no source, test, config, or report edits) from authorized repair (smallest complete fix plus necessary tests/docs; neutral continuations do not broaden scope).

Identify observed failure, expected behavior and authority, environment, revision/local state, and reproduction. Inspect commands before running. Trace the production path and separate supported cause from hypothesis.

## Enforce reproduction-first

Never apply shotgun fixes before demonstrating the defect. Isolate the failure (red) with an automated test or command before editing production code. Run historical revisions in disposable copies; never reset the active tree.

If blocked (unmocked UI, missing hardware, unavailable credentials), run the **explicit fallback protocol** before editing:

1. Declare the exact reproduction gap.
2. State the root-cause hypothesis from source/contract inspection.
3. Present the proposed fix and verification plan for user review.

## Repair when requested

Fix the supported cause, preserving unrelated behavior and existing failure signals; add a regression test. Never alter specs or weaken expectations. Read `.remora/standards/documentation.md` if docs change and update only the canonical owner.

Re-run reproduction and relevant checks; record before/after results (or missing evidence). Review the diff and untracked inventory across both axes (spec fulfillment vs standards), fix in-scope issues, and recheck.

Report cause/confidence, evidence, rationale, test protection, outcomes, and residual uncertainty. Diagnosis may finish with no change and a next diagnostic step.
