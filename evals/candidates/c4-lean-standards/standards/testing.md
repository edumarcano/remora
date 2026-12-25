# Test assurance

Trace a meaningful sample from requirement through defect and production path to an assertion and failure signal; mark each link established, inferred, or missing, naming the sample and omissions.

## Artifact proof and evidence levels

- Static inspection supports a hypothesis.
- Suite runs prove execution in that environment, not user-facing behavior.
- Passing checks and line coverage do not prove assertion strength.
- Completion requires **empirical artifact proof**: run the real interface (CLI, HTTP payload, output file) and inspect output and exit status.

### Paid and external API boundaries

Never trigger live third-party services, cloud deployments, or paid APIs (such as LLM calls) silently:

1. Mark the boundary **unverified**.
2. State why (cost, rate limits, irreversible side effects).
3. Request authorization or provide copy-pasteable manual commands with expected outputs.

## Test construction and retention

Confirm setup exercises production code instead of duplicating it. Mocks isolate external boundaries, never the behavior under test. Assertions must distinguish correct from plausible incorrect outcomes; assert representations only when contractual. Cover boundary, error, sync, and cleanup cases where relevant.

Similar tests may guard distinct transformations, wiring, persistence, or lifecycle boundaries. Retain uncertain coverage; deletion recommendations must name lost protection and supporting evidence. Never weaken expectations to match a defect.

## Defect reproduction and repairs

Repairs require **reproduction-first**: show the failure via test or command before editing production code, then verify success afterward; disclose missing evidence.

If blocked (unmocked UI, missing hardware, unavailable credentials), run the **explicit fallback protocol** before editing:

1. Declare the exact reproduction gap.
2. State the root-cause hypothesis from source inspection.
3. Propose the fix and test approach for user review.

Audits do not authorize test edits, deletion, generation, or fault injection. Deliberate faults need explicit authorization and a disposable copy or worktree, never the active tree. Do not install mutation tooling during audits. Recommend retention, stronger assertions, missing cases, owning layers, or investigation only with a specific behavior and failure signal. No changes needed is valid.
