---
name: remora-implement-plan
description: Implement an approved plan or clear scoped development request across phased work packets, including checkpoint verification, empirical artifact proof, and split-axis review.
---

# Implement the agreed outcome

Establish the target root and read `.remora/standards/engineering.md` plus applicable root and scoped project instructions (target-root relative). Report missing resources as installation gaps without fetching or inventing replacements; run host-native with no separate API or runtime.

## Task sizing gate (resume test)

Before multi-phase overhead, apply the **Resume Test**: is the task localized, unambiguous, and resumable from the user prompt plus `git diff` alone (single module or small diff, no persistence schema, public-contract, or multi-module boundary changes)?

- **Fast path:** Skip extra plan/scratch files, bulk reads of `.remora/standards/testing.md` and `.remora/standards/documentation.md`, and separate-session review. Preserve unrelated and protected files, apply the minimal change, run the direct test command (confirming exit status and observable output), inspect `git diff`, and hand off concisely with results and uncertainty.
- **Full path:** Follow the checkpointed workflow below.

## Reconcile the request with the repository

An approved plan or clear implementation request suffices; a saved plan file is optional. Treat any supplied ephemeral plan file as read-only input, not a deliverable to commit or flag as unexpected untracked state. Establish outcome, boundaries, acceptance criteria, and actual Git/local state. Recheck supplied paths, APIs, requirements, and dependencies against code. Preserve project decisions and unrelated edits; surface material contradictions before affected edits and continue safe independent work.

## Execute across phased checkpoints

Execute sequentially in verifiable work packets (single-agent or delegated subagents per permissions):

- **Packet discipline:** Implement one packet at a time; settle foundational types and contracts before procedural logic, model states explicitly, and keep local logic minimal.
- **Checkpoint verification:** Run local checks at each packet checkpoint before moving on; report blocked acceptance criteria explicitly.
- **Artifact proof:** Read `.remora/standards/testing.md`. Run the real interface (CLI, HTTP payload, diff inspection) and show observable evidence. Never weaken tests to bless a defect.
- **External and paid boundaries:** Never trigger live third-party or paid APIs silently; declare them unverified and provide manual verification commands.

Read `.remora/standards/documentation.md` when changing explanations or contracts. Update affected canonical owners where needed; preserve adequate sections, requirements, and accurate history.

## Split-axis diff review and handoff

Review the actual diff (staged, unstaged, and untracked files) using `.agents/skills/remora-review-change/SKILL.md`: evaluate **Axis 1 (Spec Fulfillment)** and **Axis 2 (Standards & Anti-Slop)** independently. Fix demonstrated blocking defects on either axis before handoff. When performing or delegating the final review, evaluate strictly from `BASE..HEAD` or the working diff plus verbatim acceptance criteria (excluding builder reasoning), and compare test changes against base-revision tests and `.remora/standards/testing.md` to catch weakened assertions or deleted coverage. Record the reviewed `git write-tree` or diff digest; if post-review edits change files, re-verify only the modified scope.

Hand off with delivered behavior, checkpoint outcomes, artifact evidence, remaining risks, and any unmet acceptance criteria. Never auto-commit, publish, or perform external operations.
