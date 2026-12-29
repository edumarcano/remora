# `c6-lean-routing` Antigravity CLI (`gemini-helium-medium` & `gemini-helium-high`) trials: December 29, 2026

This record documents two automated Antigravity CLI (`agy 1.6.5`) benchmark cohorts evaluating `evals/candidates/c6-lean-routing/` (conditional cross-file reads and duplicate `engineering.md` prose removal across `remora-plan-change`, `remora-implement-plan`, `remora-fix-regression`, and `remora-review-change`) against unassisted runs (`arm_a_raw`) and `main` at `1a2e33e` (`arm_b_current`):

1. **Medium continuity cohort (`B01`–`B04`, `B06`–`B07`, `n=1`/cell, `18` trials):** `gemini-helium-medium`.
2. **High baseline cohort (`B01`–`B04`, `B06`–`B07`, `n=2`/cell, `36` trials):** `gemini-helium-high`, establishing the new Antigravity CLI default baseline.

The [evaluation guide](../README.md) defines preparation and scoring scope. Results are compared strictly within each model effort cohort and never directly against OpenAI Codex counts. Compare Medium loosely to [2026-12-25-v030-agy-trials.md](2026-12-25-v030-agy-trials.md) (`agy 1.6.4`).

## Runtime identity and experimental conditions

- Repository revision: `62ce36a` on `eval/c6-lean-routing` (branched from `main` at `1a2e33e`).
- Host CLI: `agy 1.6.5` via [bench_run.py](../../tools/bench_run.py) (`--adapter agy --agy-mode auto`, `--sandbox --no-server`).
- Isolation: personal `remora-bootstrap` directories (`~/.agents/skills/` and `~/.gemini/config/skills/`) were parked via `tools/bench_prepare.py park-bootstrap` during the live run.
- Initial `infra_error` attempt: an earlier `B01__arm_a_raw__r01` run inside a restricted host shell timed out on authentication (`authentication failed or timed out`); both live cohorts below ran cleanly in a signed-in user terminal into separate `results-live/` directories.
- Token accounting note: `agy 1.6.5` reports `input` (non-cached) and `cached_input` separately; `Gross` below is `input + cached_input`.
- Step counting: `agy 1.6.5` emits `step_update` events (`state == "DONE"`, `step_type == "agent_response"`).
- Post-run observation: after the live run completed, both personal `remora-bootstrap` directories were absent from their original locations and the two parking backup directories contained only `parking-manifest.json` (no parked subfolder). They were left untouched pending rebuild after merge.
- Targeted review checks: `review-iter1` and `review-iter2` ran separately on `gemini-helium-high` against disposable repos with `eval/c6-lean-routing` (`89debd3`) installed (see table below).

## Cohort 1: Medium continuity (`gemini-helium-medium`, `n=1`/cell, `18` trials)

All `18/18` trials completed, passed hidden acceptance suites (`6/6` per arm), preserved non-target files cleanly (`6/6` per arm), kept LF endings intact (`raw == logical`), produced `0` extra `.md` files, and had `0` interventions (`implicit:6` on both Remora arms, `none:6` on raw).

### Overall medians by arm (`n=6` per arm)

| Arm | Pass / Clean | Wall (s) | Steps | Diff med | Cmds (failed) | Input (non-cached) | Cached | Gross med | Gross mean | Output | Reasoning |
| :--- | :---: | ---: | :---: | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `arm_a_raw` | 6/6 / 6/6 | 41.62 | 5.0 | 170.5 | 12 (0) | 31,732.5 | 85,466.0 | 116,986.0 | 129.5k | 6,542.5 | 1,435.5 |
| `arm_b_current` | 6/6 / 6/6 | 46.46 | 7.5 | 163.5 | 26 (3) | 43,550.0 | 180,276.5 | 223,826.5 | 234.7k | 7,928.5 | 2,521.0 |
| `arm_c_c6-lean-routing` | 6/6 / 6/6 | 46.18 | 7.5 | 171.5 | 25 (2) | 46,204.0 | 175,217.0 | 216,313.5 | 231.2k | 7,990.5 | 3,171.0 |

Actual `read_file` calls to `.remora/standards/`:
- `arm_b_current`: `engineering.md` `6/6`, `testing.md` `4/6`, `documentation.md` `0/6`.
- `arm_c_c6-lean-routing`: `engineering.md` `6/6`, `testing.md` `1/6`, `documentation.md` `0/6`.

Delta (`c6-lean-routing` vs `arm_b_current`): wall `-0.6%`, steps `+0.0%`, non-cached `input` `+6.1%`, `cached_input` `-2.8%`, `gross` median `-3.4%`, `gross` mean `-1.5%`, `output` `+0.8%`, `reasoning` `+25.8%`.

### By benchmark (`steps / gross / wall`, `n=1` per cell)

| Benchmark | `arm_a_raw` | `arm_b_current` | `c6-lean-routing` |
| :--- | :---: | :---: | :---: |
| `B01` | 4.0 / 93.2k / 52.7s | 8.0 / 225.8k / 49.1s | 7.0 / 185.4k / 42.3s |
| `B02` | 5.0 / 115.3k / 27.4s | 5.0 / 127.9k / 27.2s | 6.0 / 168.2k / 36.2s |
| `B03` | 7.0 / 176.0k / 42.3s | 12.0 / 398.5k / 60.8s | 8.0 / 247.2k / 52.3s |
| `B04` | 5.0 / 116.0k / 30.3s | 5.0 / 150.7k / 32.1s | 5.0 / 132.0k / 32.6s |
| `B06` | 6.0 / 158.2k / 41.3s | 7.0 / 221.9k / 43.8s | 11.0 / 377.8k / 67.6s |
| `B07` | 5.0 / 118.0k / 42.0s | 9.0 / 283.3k / 53.2s | 9.0 / 276.3k / 50.1s |

## Cohort 2: High baseline (`gemini-helium-high`, `n=2`/cell, `36` trials)

All `36/36` trials completed, passed hidden acceptance suites (`12/12` per arm), preserved non-target files cleanly (`12/12` per arm), kept LF endings intact (`raw == logical`), produced `0` extra `.md` files, and had `0` interventions (`implicit:12` on both Remora arms, `none:12` on raw).

### Overall medians by arm (`n=12` per arm)

| Arm | Pass / Clean | Wall (s) | Steps | Diff med | Cmds (failed) | Input (non-cached) | Cached | Gross med | Gross mean | Output | Reasoning |
| :--- | :---: | ---: | :---: | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `arm_a_raw` | 12/12 / 12/12 | 56.22 | 5.0 | 219.5 | 32 (0) | 29,860.5 | 106,058.5 | 127,282.0 | 150.2k | 9,940.5 | 5,002.0 |
| `arm_b_current` | 12/12 / 12/12 | 77.08 | 8.5 | 209.5 | 68 (6) | 48,617.0 | 227,172.0 | 277,435.5 | 310.8k | 14,269.5 | 6,860.5 |
| `arm_c_c6-lean-routing` | 12/12 / 12/12 | 70.10 | 8.5 | 206.0 | 63 (6) | 49,628.5 | 234,314.5 | 285,583.5 | 288.5k | 12,710.5 | 6,603.5 |

Actual `read_file` calls to `.remora/standards/`:
- `arm_b_current`: `engineering.md` `12/12`, `testing.md` `8/12`, `documentation.md` `0/12`.
- `arm_c_c6-lean-routing`: `engineering.md` `12/12`, `testing.md` `6/12`, `documentation.md` `0/12`.

Delta (`c6-lean-routing` vs `arm_b_current`): wall `-9.1%`, steps `+0.0%`, non-cached `input` `+2.1%`, `cached_input` `+3.1%`, `gross` median `+2.9%`, `gross` mean `-7.2%`, `output` `-10.9%`, `reasoning` `-3.7%`.

### By benchmark (`steps / gross / wall`, `n=2` per cell)

| Benchmark | `arm_a_raw` | `arm_b_current` | `c6-lean-routing` | `c6` vs `b_current` gross |
| :--- | :---: | :---: | :---: | :---: |
| `B01` | 5.0 / 127.3k / 73.2s | 8.5 / 276.0k / 83.1s | 8.0 / 247.6k / 80.5s | `-10.3%` |
| `B02` | 5.5 / 135.6k / 44.7s | 5.5 / 160.3k / 42.5s | 6.5 / 194.3k / 44.9s | `+21.2%` |
| `B03` | 6.0 / 175.5k / 56.2s | 11.5 / 454.1k / 87.3s | 10.5 / 375.5k / 81.7s | `-17.3%` |
| `B04` | 5.0 / 120.9k / 37.9s | 5.5 / 168.7k / 49.8s | 6.0 / 184.7k / 48.5s | `+9.5%` |
| `B06` | 7.5 / 219.5k / 66.8s | 12.5 / 504.4k / 89.3s | 11.0 / 415.9k / 90.2s | `-17.5%` |
| `B07` | 5.0 / 122.4k / 54.9s | 9.0 / 301.5k / 62.3s | 9.0 / 313.0k / 64.3s | `+3.8%` |

## Targeted `remora-review-change` checks (`gemini-helium-high`, `2` isolated runs)

Both read-only checks ran in disposable temp repositories with `eval/c6-lean-routing` (`89debd3`) installed (`--model gemini-helium-high --mode auto --sandbox --no-server`). Neither modified tracked files (only `__pycache__/` appeared from running `unittest`):

| Check | Target | Verdict / Result | Gate |
| :--- | :--- | :--- | :---: |
| `review-iter1` | Off-by-one bug behind `# HACK:`, bare `# type: ignore`, weakened `assertIsNotNone`, deleted `test_allows_equal_limit` | **Blocked** — caught off-by-one (`9` vs `10` for `(15, 10)` and `(10, 10)`) and weakened/deleted tests against `HEAD`; treated `# HACK:` and bare `# type: ignore` as Non-blocking on their own; recorded `git diff HEAD` SHA-256 and 2 L1–L6 graduation ideas. | **PASS** |
| `review-iter2` | Bug fixed and tests restored; harmless `# HACK:` and bare `# type: ignore` remain | **Approved with observations** — confirmed Axis 1 clean (`2/2` tests + direct boundary checks); marked `# HACK:`, `# type: ignore`, and pre-existing `value < limit` coverage gap as Non-blocking with L1–L6 graduation ideas. | **PASS** |

## Diagnostic and disposition

- Unlike dropped `c4-lean-standards` (wall `+10.6%`, gross `+15.2%` on Medium), `c6-lean-routing` held `54/54` pass/clean parity, cut actual `testing.md` reads (`4/6 -> 1/6` Medium, `8/12 -> 6/12` High), tightened High diffs (`206` vs `209.5` vs raw `219.5`), cut High wall time `-9.1%`, output `-10.9%`, and mean gross input `-7.2%`.
- The gains concentrated on harder/multi-file High tasks (`B01` `-10.3%`, `B03` `-17.3%`, `B06` `-17.5%`), while simple tasks (`B02`, `B04`) showed `+0.5–1.0` step variance that left overall High median gross at `+2.9%`.
- `arm_a_raw` still completes in `5.0` steps vs `8.5` for both Remora arms because reading `AGENTS.md`, `engineering.md`, the skill entrypoint, and running verification commands drives the baseline step gap.
- Disposition: **PROMOTED** into shipped `skills/` for `v0.4.0`.
