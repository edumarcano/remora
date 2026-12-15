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
