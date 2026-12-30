# Changelog

All notable changes to this project will be documented in this file.

Release tags (`vX.Y.Z`) are human milestones, not strict SemVer: installs pin exact Git commit SHAs (`source_revision`), prompt edits can shift agent behavior, and bumps reflect rough scope (patch = small fix, minor = workflow/tooling change or release batch, major = breaking redesign).

## [0.4.0] - 2026-12-30

### Added
- **Candidate overlay and High baseline evaluation record (`c6-lean-routing`):** Add `evals/candidates/c6-lean-routing/`, `evals/records/2026-12-29-c6-lean-routing-agy.md` (54 `agy 1.6.5` trials across `gemini-helium-medium` and `gemini-helium-high` plus `review-iter1`/`review-iter2` checks), and `docs/decisions.md` dispositions establishing `gemini-helium-high` (`n=2`/cell on `B01`–`B04`, `B06`–`B07`) as the default Antigravity CLI baseline.
- **Retired-skill upgrade support (`helpers/install.py`, `tests/test_lifecycle.py`):** Track removed skills via `RETIRED_PAYLOAD` so `--update` cleanly deletes unmodified `remora-remediate-project` installs from older manifests while preserving local edits as conflicts.

### Changed
- **PR trigger, body, and required model attribution (`remora-prepare-pr`, `standards/engineering.md`, `templates/AGENTS.md`, `AGENTS.md`):** Broaden the `remora-prepare-pr` description trigger, route PR creation/updates to the skill in shared guidance, make `Models:` attribution required when explicitly known (with project opt-out), streamline the body structure (dropping the hard 20-line ceiling and fixed bullet counts), and keep unauthorized merges as the sole boundary.
- **Conditional cross-file reads (`remora-plan-change`, `remora-implement-plan`, `remora-fix-regression`, `remora-review-change`):** Promote `c6-lean-routing`, removing duplicate `engineering.md` prose and narrowing cross-file reads (cutting `testing.md` reads from `4/6` to `1/6` Medium and `8/12` to `6/12` High, and reducing High wall time `-9.1%`, output `-10.9%`, and mean gross input `-7.2%` across `36` trials).
- **Streamlined non-benchmark skills:** Tighten `remora-prepare-release` (dropping the SemVer tutorial, recurring `LICENSE` check, and forced `CHANGELOG.md`/GitHub/SemVer assumptions), `remora-audit-documentation`, `remora-audit-harness`, `remora-audit-tests`, and `remora-bootstrap`, and sync `docs/product-spec.md`, `README.md`, `compatibility/README.md`, and `tests/test_bench_runner.py` (`c5-determinism-ratchet` historical overlay expectation).

### Removed
- **`remora-remediate-project` skill:** Retire `skills/remora-remediate-project/SKILL.md` (reducing the shipped specialist workflow set from ten to nine) and remove it from `helpers/install.py` `PAYLOAD` and `tools/prepare_trials.py`.

## [0.3.0] - 2026-12-25

### Added
- **Optional PR model attribution (`remora-prepare-pr`):** Add an optional one-line `Models: <role> (<host> / <model>), ...` footer for explicitly known runtime, delegation, or user-supplied roles while preserving prior entries on updates and omitting unknown roles.
- **Antigravity CLI benchmark adapter (`tools/bench_run.py`):** Add `--adapter agy` with `agy 1.6.4` `stream-json` parsing for isolated trials, separate non-cached `input` and `cached_input` token accounting, step/command tracking, and implicit skill-discovery verification.
- **Harder benchmark and audit fixtures (`B06`, `B07`, `F14`):** Add `B06` (tiered discounts/tax with module-boundary and legacy dead-code traps), `B07` (stateful workflow transitions with isolated mutant-probe test grading), `F14` (harness determinism-ratchet and rule-retirement fixture), and `logical_diff_lines` scoring in `tools/bench_score.py`.
- **`v0.3.0` evaluation records and candidate overlays:** Add `evals/candidates/c4-lean-standards/`, `evals/candidates/c5-determinism-ratchet/`, `evals/records/2026-12-25-v030-agy-trials.md`, and disposition entries in `docs/decisions.md` (recording `c4-lean-standards` dropped and `c5-determinism-ratchet` promoted).

### Changed
- **Determinism-ratchet workflows (`remora-audit-harness`, `remora-remediate-project`, `remora-review-change`, `remora-audit-tests`, `standards/testing.md`):** Shift harness retrospectives to an L1-to-L7 determinism ladder with prose rule retirement, add dead-code/unused-export, import-boundary, and AST codemod hygiene to remediation, flag workaround comments and unexplained suppressions as non-blocking unless masking a demonstrated defect in review (with optional L1-to-L6 graduation observations), and add a verification-pattern table and repo-owned CLI/feature-map guidance to testing standards.
- **Benchmark baseline label and summaries (`tools/bench_schema.py`, `tools/bench_prepare.py`, `tools/bench_score.py`):** Rename baseline arm `arm_b_v011` to `arm_b_current` (legacy `arm_b_v011` is now rejected by schema validation) and display benchmark titles in `bench_score.py` summaries.
- **Editorial, spec, and self-host alignment:** Replace the fixed banned-word list in `standards/documentation.md` with a concise filler/promotional-prose rule, update `docs/product-spec.md` section 8.1 to match `remora-prepare-release` editing `CHANGELOG.md` directly in the working tree, and align repository `AGENTS.md` standard reads with conditional `c1-adaptive-sizing` guidance.

## [0.2.0] - 2026-12-14

### Added
- **Benchmark evaluation suite (`B01`–`B05`):** Add five Python standard-library benchmark challenges with offline hidden acceptance suites (`evals/benchmarks/`) and isolated preparation, Codex execution, manual Antigravity collection, and scoring helpers (`tools/bench_prepare.py`, `tools/bench_run.py`, `tools/bench_score.py`, `tools/bench_schema.py`).
- **Decision log and `v0.2.0` evaluation records:** Add `docs/decisions.md` and empirical benchmark records covering Codex CLI (`gpt-6.2-sol`, `gpt-6-astra`), targeted multi-iteration `c3` review verification, and an Antigravity `gemini-4-hydrogen` parity spot-check (`evals/records/`).

### Changed
- **Adaptive task-sizing gate (`remora-implement-plan`, `remora-fix-regression`):** Add a Resume Test sizing gate routing localized, single-module edits to a fast path while preserving mandatory reproduction-first checks, `git diff` review, and full checkpointed execution for broader changes.
- **Diff-digest review freshness (`remora-implement-plan`, `remora-review-change`):** Enforce base-vs-diff review isolation against `BASE..HEAD` (including test-change comparisons against base tests) and track `git write-tree` or diff digests so follow-up passes re-verify only modified scope.
- **Documentation and content verification:** Reconcile documentation counts, compatibility statuses, and anti-slop hygiene across core guides and standards, and extend `tools/check_content.py` to check top-level `evals/benchmarks/*.md` while excluding challenge workspaces and candidate overlays.

## [0.1.1] - 2026-12-06

### Changed
- Tightened `remora-plan-change` to require explicit non-goals, key edge cases, exact file paths/contracts over shorthand, and self-contained consolidation of resolved alignment decisions.
- Clarified in `remora-implement-plan` that ephemeral handoff plan files are read-only inputs excluded from unexpected untracked-file flags, and that final split-axis review may be handed off to a separate reviewer session or model when requested.
- Updated repository name and specification references from `remora-harness` to `remora`.

## [0.1.0] - 2026-10-23

### Added
- **Ten specialist workflows:** Installed under `.agents/skills/` for end-to-end development lifecycles (`remora-plan-change`, `remora-implement-plan`, `remora-fix-regression`, `remora-review-change`, `remora-prepare-pr`, `remora-prepare-release`, `remora-remediate-project`, `remora-audit-documentation`, `remora-audit-tests`, and `remora-audit-harness`).
- **Core engineering standards:** Introduced `.remora/standards/engineering.md`, `.remora/standards/documentation.md`, and `.remora/standards/testing.md`, defining core principles, the documentation refactoring threshold, anti-slop rules, reproduction-first defect repairs, and artifact proof.
- **Deterministic installation & lifecycle helper:** Added `helpers/install.py` supporting preview/apply modes, atomic updates with Plan SHA-256 tokens, before-image backups, manifest integrity verification, and safe removal.
- **Standalone bootstrap package:** Added `tools/package.py` to build an inert, self-contained `remora-bootstrap` bundle (`bundle.json`, `payload.zip`) for global host discovery without runtime Git dependencies.
- **Multi-host compatibility:** Validated discovery and execution across OpenAI Codex CLI, Cursor Agents Window / Composer, and Google Antigravity.
- **Evaluation framework:** Added test fixture suite (`evals/fixtures/F01`–`F13`), frozen rubrics in `evals/README.md`, and 11 dated empirical observation records.
- **Repository licensing:** Added standard MIT License.
