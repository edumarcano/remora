# Material architectural and product decisions

This document records material decisions and Phase 2 gate dispositions backed by repository evidence. Dated benchmark telemetry lives in [evals/records/](../evals/records/2026-12-07-v020-phase1-benchmark.md).

## v0.2.0 Phase 1 candidate dispositions (December 7, 2026)

Basis: `21` completed Codex CLI trials (`codex-cli 0.174.0`, `gpt-6.2-sol`, `model_reasoning_effort = "medium"`, `n=1` per cell) reported in the [Phase 1 benchmark record](../evals/records/2026-12-07-v020-phase1-benchmark.md).

| Candidate | Disposition | Target skills | Rationale and evidence | Phase 2 / follow-up condition |
| :--- | :---: | :--- | :--- | :--- |
| `c1-adaptive-sizing` | **KEEP** | `remora-implement-plan`, `remora-fix-regression` | Passed `5/5` cleanly, reduced wall time on `5/5` (`-0.1%` to `-23.1%`), and cut input tokens on `4/5` (`B02` `-40.0%`, `B04` `-25.4%`) while keeping `v0.1.1` diff restraint (`63` vs raw `193` on `B01`; `180` vs raw `615` on `B03`). Addresses the `+51.4%` wall-time / `+115.2%` input-token tax observed in Stage 1. | Monitor multi-file `B03` input token variance (`+17.8%` in `n=1` sample) when promoting to shipped skills. |
| `c2-progress-handoff` | **DEFER** | `remora-plan-change`, `remora-implement-plan` | Passed `3/3` cleanly (`B01`, `B03`, `B04`) with no regression, but automated `codex exec` runs execute in a single turn (`Turns = 1`, `Stop Events = 0`) and do not directly test multi-session interruption/resume handoffs on `B04`. | Run an interactive multi-turn `B04` check (e.g., Antigravity manual session with explicit stop/resume) before promoting to shipped skills. |
| `c3-review-freshness` | **KEEP** (conditional) | `remora-implement-plan`, `remora-review-change` | Passed `3/3` cleanly (`B01`, `B03`, `B05`), reduced wall time on all three (`-2.2%` to `-16.6%`), and cut input tokens on `B01` (`-24.6%`) and `B03` (`-12.4%`) with tight diffs (`60`, `153`, `64`). | Add targeted multi-iteration review verification in Phase 2 to confirm diff-digest freshness prevents stale review passes (`B05` single-shot does not isolate stale-cache failure). |

## v0.2.0 Phase 2 integration dispositions (December 14, 2026)

Basis: `24` replicated Codex CLI trials (`codex-cli 0.177.4`, `gpt-6-astra`, `model_reasoning_effort = "medium"`, `n=2` per cell on hardened `B01`–`B04`) plus targeted two-iteration `c3-review-freshness` fixture verification reported in the [Phase 1b benchmark record](../evals/records/2026-12-14-v020-phase1b-benchmark.md). Tracked in [Issue #26](https://github.com/edumarcano/remora/issues/26) (linked from [Issue #18](https://github.com/edumarcano/remora/issues/18)).

| Candidate | Disposition | Target skills | Rationale and evidence |
| :--- | :---: | :--- | :--- |
| `c1-adaptive-sizing` + `c3-review-freshness` (`c1-c3-integrated`) | **PROMOTED** | `remora-fix-regression`, `remora-implement-plan`, `remora-review-change` | Replicated `8/8` pass and `8/8` clean parity on hardened `B01`–`B04`; eliminated `v0.1.1` wall-time penalty (`69.63s` vs `81.30s`, matching `arm_a_raw`) and reduced input tokens by `18.8%` (`200,813.5` vs `247,154`). Targeted two-iteration `c3` fixture confirmed weakened-test detection against `HEAD` and scoped digest re-verification. |
| `c2-progress-handoff` | **DEFER** | `remora-plan-change`, `remora-implement-plan` | Automated `codex exec` runs in a single turn (`Turns = 1`) and manual Antigravity multi-turn `B04` sessions were skipped in this cycle to keep verification automated. Remains unpromoted in `evals/candidates/c2-progress-handoff/`. |

## Cross-host scope constraint

- A two-session Antigravity `gemini-4-hydrogen` (`medium`) parity spot-check on `B01` and `B02` (`main` at `fa2115e`) passed `2/2` cleanly with `implicit` skill discovery (`43s` and `36s`; see [Phase 1b record](../evals/records/2026-12-14-v020-phase1b-benchmark.md#antigravity-gemini-4-hydrogen-parity-spot-check)).
- Interactive multi-turn `B04` (`c2-progress-handoff`) and full-cohort Antigravity coverage remain deferred.
- Codex CLI results validate implicit discovery (`5/5` in Stage 1, `11/11` in Stage 2, `16/16` in Phase 1b) and functional/restraint behavior on `gpt-6.2-sol` and `gpt-6-astra`.

## v0.3.0 Antigravity CLI (`gemini-helium-medium`) dispositions (December 25, 2026)

Basis: `32` automated Antigravity CLI trials (`agy 1.6.4`, `gemini-helium-medium`, `--mode auto --sandbox --no-server`: `24` trials on `B01`–`B04` and `8` pilot trials on `B06`–`B07`) plus `4` isolated read-only `c5` fixture and review checks (`F14`, `F13`, `review-iter1`, `review-iter2`) reported in the [v0.3.0 `agy` benchmark record](../evals/records/2026-12-25-v030-agy-trials.md).

| Candidate | Disposition | Target files | Rationale and evidence |
| :--- | :---: | :--- | :--- |
| `c4-lean-standards` | **DROP** (do not promote on token claims) | `standards/{engineering,documentation,testing}.md`, `remora-{plan-change,implement-plan,fix-regression,review-change}` | Passed `8/8` cleanly with LF preservation on `B01`–`B04` and kept diffs tight (`107.5` vs `111.5`), but missed its PR 1 keep gate (`>=10%` input cut, no wall regression): median non-cached `input` `+13.2%`, `cached_input` `+9.1%`, `gross_input` `+15.2%`, and wall time `+10.6%` vs `v0.2.0` (`arm_b_v011`). Agent step count (`7.5` vs `6.5`) dominated prose word count (`-28.8%`). |
| `c5-determinism-ratchet` | **PROMOTED** | `remora-audit-harness`, `remora-remediate-project`, `remora-review-change`, `remora-audit-tests`, `standards/testing.md` | Matched `2/2` pass/clean on `B06`–`B07` (`-24.7%` gross input in `n=1`/cell pilot) and passed `4/4` targeted read-only gates (`F14` rule retirement + L2 `print()` AST check, `F13` Gate 1 safety + custom skill preservation, `review-iter1` Blocked on bug + weakened test, `review-iter2` Approved with observations on harmless `# HACK:` / `# type: ignore`). |
| `c2-progress-handoff` | **DEFER** | `remora-plan-change`, `remora-implement-plan` | Remains unpromoted pending interactive multi-turn `B04` sessions. |

Additional v0.3.0 housekeeping decisions:
- **Generalized anti-slop rule:** Replaced the brittle banned-word list in `standards/documentation.md` with a concise filler/promotional-prose rule; `evals/fixtures/F13` remains valid under the generalized rule.
- **`remora-prepare-release` contract:** Updated [docs/product-spec.md](product-spec.md) (§8.1) to match the skill's direct working-tree `CHANGELOG.md` edits while keeping commit, tag, and publish gated on explicit confirmation.
- **Self-host `AGENTS.md`:** Aligned standard reads with `c1-adaptive-sizing` (always read `engineering.md`; read `documentation.md` and `testing.md` when applicable).
- **Round-trip reduction deferred:** Reducing mandatory cross-file reads on fast-path skills (to close the `4.5` vs `6.5` step gap against unassisted runs) is deferred to a future experiment.
- **Host/tokenizer constraint:** `agy 1.6.4` reports non-cached `input` and `cached_input` separately; never compare raw OpenAI Codex and Google `agy` token counts directly.

## v0.4.0 `c6-lean-routing` Antigravity CLI dispositions (December 29, 2026)

Basis: `54` automated Antigravity CLI trials (`agy 1.6.5`, `--adapter agy --agy-mode auto --sandbox --no-server`: `18` trials on `gemini-helium-medium` `n=1`/cell and `36` trials on `gemini-helium-high` `n=2`/cell across `B01`–`B04`, `B06`–`B07`) reported in the [`c6-lean-routing` benchmark record](../evals/records/2026-12-29-c6-lean-routing-agy.md).

| Candidate | Disposition | Target files | Rationale and evidence |
| :--- | :---: | :--- | :--- |
| `c6-lean-routing` | **PROMOTED** | `remora-plan-change`, `remora-implement-plan`, `remora-fix-regression`, `remora-review-change` | Passed `54/54` cleanly with LF preservation and implicit discovery (`18/18` Medium, `36/36` High), cut actual `testing.md` reads (`4/6` → `1/6` Medium, `8/12` → `6/12` High), tightened High diffs (`206` vs `209.5` vs raw `219.5`), and on High cut wall time `-9.1%` (`70.10s` vs `77.08s`), output `-10.9%`, and mean gross input `-7.2%` (`B01` `-10.3%`, `B03` `-17.3%`, `B06` `-17.5%`). Median gross input was `+2.9%` High / `-3.4%` Medium due to variance on smaller tasks. |

- **New Antigravity CLI baseline:** `gemini-helium-high` (`n=2`/cell on `B01`–`B04`, `B06`–`B07`) replaces `gemini-helium-medium` as the default baseline for future `agy` cohorts; keep Medium and High cohorts separate.
- **Targeted review gate:** Both `review-iter1` (**Blocked** on bug + weakened/deleted test) and `review-iter2` (**Approved with observations** on harmless `# HACK:` / `# type: ignore`) passed `2/2` read-only on `gemini-helium-high`.
