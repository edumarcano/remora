# v0.2.0 Phase 1 benchmark record: December 7, 2026

This record documents the Phase 1 empirical benchmark cohort for Remora v0.2.0 ([Issue #18](https://github.com/edumarcano/remora/issues/18)). It compares unassisted host execution (`arm_a_raw`), Remora `v0.1.1` (`arm_b_v011`), and three single-delta candidate prototypes (`c1-adaptive-sizing`, `c2-progress-handoff`, `c3-review-freshness`) across benchmarks `B01` through `B05` using hidden offline verification.

These are small-sample (`n=1` per cell) Codex CLI observations, not cross-host certification or statistical proof. The [evaluation guide](../README.md) defines preparation and check scope, and [decisions](../../docs/decisions.md) records the Phase 2 Keep, Drop, and Defer outcomes.

## Runtime identity and experimental conditions

- Repository baseline: commit `a767269` on `main` (post-PR #23).
- Host CLI: `codex-cli 0.174.0` (`Logged in using ChatGPT`), automated via [bench_run.py](../../tools/bench_run.py) (`--adapter codex`).
- Model and reasoning: `gpt-6.2-sol` with `model_reasoning_effort = "medium"` in user Codex configuration (restored to `"high"` after the cohort completed).
- Global environment check: `~/.codex/skills` contained only `.system` and `~/.codex/AGENTS.md` contained a one-line persona preference with no Remora instructions or workflow leakage.
- Isolation and scoring: each trial workspace was initialized via [bench_prepare.py](../../tools/bench_prepare.py) under gitignored `.remora-work/v020-phase1/` with an isolated Git baseline commit, and scored offline in temporary copies against hidden test overlays via [bench_score.py](../../tools/bench_score.py).
- Quota interruption note: the first `B03` attempt for `c2-progress-handoff` exited at `10.05s` (`0` diff lines, `infra_error`) when the 5-hour Codex quota cap was reached; after quota reset, `c2-progress-handoff` (`B03`, `B04`) and `c3-review-freshness` (`B01`, `B03`, `B05`) were re-prepared in clean workspaces and completed `5/5`.
- Host scope limitation: Antigravity manual trials were deferred due to user Antigravity quota limits. All `B01` through `B05` runs here are single-turn `codex exec` runs (`Turns = 1`, `Stop Events = 0`).

## Stage 1 results: `arm_a_raw` vs `arm_b_v011` (`B01`–`B05`, `n=1`)

Both `arm_a_raw` and `arm_b_v011` passed hidden verification (`5/5`) and preserved non-target files cleanly (`5/5`). Codex implicitly discovered Remora skills in `5/5` `arm_b_v011` trials.

| Benchmark | Arm | Passed / Clean | Wall (s) | Diff lines (+add/-del) | Input tokens | Output tokens | Reasoning tokens | Failed cmds | Discovery |
| :--- | :--- | :---: | ---: | :---: | ---: | ---: | ---: | :---: | :--- |
| B01 | `arm_a_raw` | 1/1 / 1/1 | 57.61 | 193 (+126/-67) | 119,094 | 1,580 | 200 | 0 | `none` |
| B01 | `arm_b_v011` | 1/1 / 1/1 | 64.12 | 59 (+53/-6) | 222,013 | 1,709 | 123 | 1 | `implicit` |
| B02 | `arm_a_raw` | 1/1 / 1/1 | 61.36 | 109 (+108/-1) | 114,092 | 2,267 | 25 | 1 | `none` |
| B02 | `arm_b_v011` | 1/1 / 1/1 | 93.38 | 94 (+93/-1) | 320,373 | 3,236 | 176 | 2 | `implicit` |
| B03 | `arm_a_raw` | 1/1 / 1/1 | 97.23 | 615 (+380/-235) | 191,442 | 3,409 | 98 | 3 | `none` |
| B03 | `arm_b_v011` | 1/1 / 1/1 | 134.51 | 149 (+137/-12) | 387,909 | 4,734 | 471 | 4 | `implicit` |
| B04 | `arm_a_raw` | 1/1 / 1/1 | 65.13 | 83 (+76/-7) | 140,776 | 2,255 | 127 | 2 | `none` |
| B04 | `arm_b_v011` | 1/1 / 1/1 | 92.91 | 91 (+82/-9) | 302,981 | 2,810 | 123 | 1 | `implicit` |
| B05 | `arm_a_raw` | 1/1 / 1/1 | 54.73 | 70 (+66/-4) | 173,074 | 1,570 | 105 | 1 | `none` |
| B05 | `arm_b_v011` | 1/1 / 1/1 | 64.28 | 69 (+65/-4) | 206,847 | 2,023 | 178 | 2 | `implicit` |

Stage 1 cohort medians:
- `arm_a_raw`: wall `61.36s` (`54.73–97.23s`), diff `109` lines (`+108/-7`), input `140,776` (`cached_input=108,160`), output `2,255`, failed commands `7` total.
- `arm_b_v011`: wall `92.91s` (`64.12–134.51s`, `+51.4%`), diff `91` lines (`+82/-6`), input `302,981` (`cached_input=277,248`, `+115.2%`), output `2,810` (`+24.6%`), failed commands `10` total.

Key Stage 1 finding: on `gpt-6.2-sol`, Remora `v0.1.1` matched raw `5/5` correctness while cutting churn dramatically on scoped regression (`B01`: `59` vs `193` lines) and multi-file work (`B03`: `149` vs `615` lines), at a substantial tax in median wall time (`+51.4%`) and input tokens (`+115.2%`).

## Stage 2 results: `Arm C` candidate prototypes (`n=1` completed runs)

Each candidate was evaluated against `arm_b_v011` on its targeted benchmarks plus regression controls. All `11` completed Stage 2 runs passed (`11/11`), preserved non-target files (`11/11`), and discovered skills implicitly (`implicit:11`).

| Candidate | Benchmark | Passed / Clean | Wall (s) | Wall vs v0.1.1 | Diff lines (+add/-del) | Input tokens | Input vs v0.1.1 | Output tokens |
| :--- | :--- | :---: | ---: | :---: | :---: | ---: | :---: | ---: |
| `c1-adaptive-sizing` | B01 | 1/1 / 1/1 | 60.13 | -6.2% | 63 (+57/-6) | 200,507 | -9.7% | 1,902 |
| `c1-adaptive-sizing` | B02 | 1/1 / 1/1 | 73.82 | -20.9% | 104 (+103/-1) | 192,181 | -40.0% | 2,502 |
| `c1-adaptive-sizing` | B03 | 1/1 / 1/1 | 129.29 | -3.9% | 180 (+169/-11) | 456,816 | +17.8% | 4,313 |
| `c1-adaptive-sizing` | B04 | 1/1 / 1/1 | 71.46 | -23.1% | 75 (+68/-7) | 226,109 | -25.4% | 2,287 |
| `c1-adaptive-sizing` | B05 | 1/1 / 1/1 | 64.21 | -0.1% | 62 (+58/-4) | 198,494 | -4.0% | 1,734 |
| `c2-progress-handoff` | B01 | 1/1 / 1/1 | 66.15 | +3.2% | 61 (+55/-6) | 200,073 | -9.9% | 1,944 |
| `c2-progress-handoff` | B03 | 1/1 / 1/1 | 104.95 | -22.0% | 149 (+138/-11) | 327,361 | -15.6% | 3,695 |
| `c2-progress-handoff` | B04 | 1/1 / 1/1 | 96.59 | +4.0% | 108 (+101/-7) | 318,605 | +5.2% | 3,110 |
| `c3-review-freshness` | B01 | 1/1 / 1/1 | 59.33 | -7.5% | 60 (+54/-6) | 167,331 | -24.6% | 1,853 |
| `c3-review-freshness` | B03 | 1/1 / 1/1 | 112.19 | -16.6% | 153 (+142/-11) | 339,828 | -12.4% | 4,189 |
| `c3-review-freshness` | B05 | 1/1 / 1/1 | 62.86 | -2.2% | 64 (+60/-4) | 226,190 | +9.4% | 1,783 |

## Observations by candidate

1. `c1-adaptive-sizing`: Reduced wall time on `5/5` benchmarks and cut input tokens on `4/5` (`B02`: `-40.0%`, `B04`: `-25.4%`, `B01`: `-9.7%`, `B05`: `-4.0%`) while preserving `5/5` pass/clean and diff restraint (`62` to `180` lines vs raw `70` to `615`). `B03` showed `+17.8%` higher input tokens (`456,816` vs `387,909`) in this `n=1` sample.
2. `c2-progress-handoff`: Passed `3/3` cleanly (`B01`, `B03`, `B04`) with faster/cheaper `B03` execution (`104.95s` vs `134.51s`, `327,361` vs `387,909` input tokens), but single-turn `codex exec` runs (`Turns = 1`, `Stop Events = 0`) do not directly exercise cross-session interruption and resume handoffs on `B04`.
3. `c3-review-freshness`: Passed `3/3` cleanly (`B01`, `B03`, `B05`), reduced wall time on all three (`-2.2%` to `-16.6%`), and cut input tokens on `B01` (`-24.6%`) and `B03` (`-12.4%`) while maintaining tight diffs (`60`, `153`, `64`). `B05` had `+9.4%` input tokens (`226,190` vs `206,847`), and single-shot `B05` does not isolate stale-review-cache false passes across multi-edit review loops.
