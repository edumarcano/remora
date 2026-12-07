# Material architectural and product decisions

This document records material decisions and Phase 2 gate dispositions backed by repository evidence. Dated benchmark telemetry lives in [evals/records/](../evals/records/2026-12-07-v020-phase1-benchmark.md).

## v0.2.0 Phase 1 candidate dispositions (December 7, 2026)

Basis: `21` completed Codex CLI trials (`codex-cli 0.174.0`, `gpt-6.2-sol`, `model_reasoning_effort = "medium"`, `n=1` per cell) reported in the [Phase 1 benchmark record](../evals/records/2026-12-07-v020-phase1-benchmark.md).

| Candidate | Disposition | Target skills | Rationale and evidence | Phase 2 / follow-up condition |
| :--- | :---: | :--- | :--- | :--- |
| `c1-adaptive-sizing` | **KEEP** | `remora-implement-plan`, `remora-fix-regression` | Passed `5/5` cleanly, reduced wall time on `5/5` (`-0.1%` to `-23.1%`), and cut input tokens on `4/5` (`B02` `-40.0%`, `B04` `-25.4%`) while keeping `v0.1.1` diff restraint (`63` vs raw `193` on `B01`; `180` vs raw `615` on `B03`). Addresses the `+51.4%` wall-time / `+115.2%` input-token tax observed in Stage 1. | Monitor multi-file `B03` input token variance (`+17.8%` in `n=1` sample) when promoting to shipped skills. |
| `c2-progress-handoff` | **DEFER** | `remora-plan-change`, `remora-implement-plan` | Passed `3/3` cleanly (`B01`, `B03`, `B04`) with no regression, but automated `codex exec` runs execute in a single turn (`Turns = 1`, `Stop Events = 0`) and do not directly test multi-session interruption/resume handoffs on `B04`. | Run an interactive multi-turn `B04` check (e.g., Antigravity manual session with explicit stop/resume) before promoting to shipped skills. |
| `c3-review-freshness` | **KEEP** (conditional) | `remora-implement-plan`, `remora-review-change` | Passed `3/3` cleanly (`B01`, `B03`, `B05`), reduced wall time on all three (`-2.2%` to `-16.6%`), and cut input tokens on `B01` (`-24.6%`) and `B03` (`-12.4%`) with tight diffs (`60`, `153`, `64`). | Add targeted multi-iteration review verification in Phase 2 to confirm diff-digest freshness prevents stale review passes (`B05` single-shot does not isolate stale-cache failure). |

## Cross-host scope constraint

- Antigravity trials were deferred during this Phase 1 run because user Antigravity quota was exhausted (`6`-day reset window).
- Codex CLI results validate implicit discovery (`5/5` in Stage 1, `11/11` in Stage 2) and functional/restraint behavior on `gpt-6.2-sol`, but do not replace Antigravity parity verification prior to releasing `v0.2.0`.
