# v0.2.0 Phase 1b replication and targeted review check: December 14, 2026

This record documents the replicated Phase 1b Codex CLI cohort and targeted `c3-review-freshness` verification for Remora v0.2.0 ([Issue #18](https://github.com/edumarcano/remora/issues/18), [Issue #26](https://github.com/edumarcano/remora/issues/26)). It evaluates the hardened `B01`–`B04` acceptance suites against unassisted host execution (`arm_a_raw`), Remora `v0.1.1` (`arm_b_v011`), and the integrated candidate overlay `c1-c3-integrated` (`arm_c_c1-c3-integrated`, combining `c1-adaptive-sizing` and `c3-review-freshness`).

The [evaluation guide](../README.md) defines preparation and scoring scope, and [decisions](../../docs/decisions.md) records the Phase 2 promotion dispositions.

## Runtime identity and experimental conditions

- Repository baseline: commit `8a03f18` on `main` (post-PR #25).
- Host CLI: `codex-cli 0.177.4`, automated via [bench_run.py](../../tools/bench_run.py) (`--adapter codex`).
- Model and reasoning: `gpt-6-astra` with `model_reasoning_effort = "medium"`.
- Isolation and scoring: `24` trials (`B01`–`B04` × 3 arms × `repeats=2`) prepared via [bench_prepare.py](../../tools/bench_prepare.py) under gitignored `.remora-work/v020-phase1b/` and scored offline against hardened hidden suites via [bench_score.py](../../tools/bench_score.py).
- Excluded attempt: one initial `B02__arm_c_c1-c3-integrated__r02` attempt exited with `infra_error` (`17.92s`, `0` diff lines) upon hitting the workspace spend cap; after quota reset, its result directory was cleared and all remaining trials completed cleanly.
- Host scope limitation: interactive `B04` multi-turn `c2-progress-handoff` sessions were skipped in this cycle; cross-host Antigravity parity was spot-checked on `B01` and `B02` against `main` (`fa2115e`).

## Replicated Codex results (`B01`–`B04`, `n=2` per cell, `24` trials)

All `24/24` trials passed the hardened hidden suites (`8/8` per arm) and preserved non-target files cleanly (`8/8` per arm). Codex implicitly discovered Remora skills in `16/16` Remora trials (`arm_b_v011` and `arm_c_c1-c3-integrated`).

### Overall cohort medians by arm (`n=8` per arm)

| Arm | Passed / Clean | Wall (s) med (min–max) | Raw diff med (+add/-del) | Input tokens med | Cached input med | Output tokens med | Reasoning med | Failed cmds |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: | ---: | :---: |
| `arm_a_raw` | 8/8 / 8/8 | 69.63 (48.34–92.36) | 187.5 (+120.5/-67)* | 161,799.5 | 143,104 | 2,257.5 | 111 | 17 |
| `arm_b_v011` | 8/8 / 8/8 | 81.30 (52.30–128.69) | 94.5 (+92/-6.5) | 247,154 | 223,616 | 2,896.5 | 201.5 | 24 |
| `arm_c_c1-c3-integrated` | 8/8 / 8/8 | 69.63 (52.98–114.41) | 87.5 (+83.5/-6.5) | 200,813.5 | 176,960 | 2,434 | 158 | 24 |

*\*`arm_a_raw` raw diff totals include Windows CRLF line-ending rewrites; with `--ignore-cr-at-eol`, logical diffs were `+57/-4` and `+58/-4` on `B01`, `+93/-1` and `+98/-1` on `B02`, and `+147/-11` and `+146/-11` on `B03`. Both Remora arms preserved LF line endings cleanly (`raw == logical`).*

### By benchmark and arm (`n=2` per cell)

| Benchmark | Arm | Passed / Clean | Wall (s) med | Raw diff med (+add/-del) | Input tokens med | Output tokens med | Failed cmds |
| :--- | :--- | :---: | ---: | :---: | ---: | ---: | :---: |
| B01 | `arm_a_raw` | 2/2 / 2/2 | 50.19 | 187.5 (+120.5/-67)* | 137,930 | 1,495 | 0 |
| B01 | `arm_b_v011` | 2/2 / 2/2 | 56.49 | 57.5 (+52/-5.5) | 171,762.5 | 1,719.5 | 2 |
| B01 | `arm_c_c1-c3-integrated` | 2/2 / 2/2 | 53.60 | 57 (+51.5/-5.5) | 185,695 | 1,606.5 | 4 |
| B02 | `arm_a_raw` | 2/2 / 2/2 | 73.87 | 221.5 (+158/-63.5)* | 181,298 | 2,392 | 7 |
| B02 | `arm_b_v011` | 2/2 / 2/2 | 81.30 | 94.5 (+93.5/-1) | 246,020.5 | 2,845.5 | 6 |
| B02 | `arm_c_c1-c3-integrated` | 2/2 / 2/2 | 81.16 | 95.5 (+94.5/-1) | 222,946.5 | 2,679 | 7 |
| B03 | `arm_a_raw` | 2/2 / 2/2 | 91.79 | 605.5 (+370.5/-235)* | 209,258 | 3,583.5 | 8 |
| B03 | `arm_b_v011` | 2/2 / 2/2 | 124.34 | 164 (+152.5/-11.5) | 363,791 | 4,616.5 | 9 |
| B03 | `arm_c_c1-c3-integrated` | 2/2 / 2/2 | 112.59 | 149.5 (+138.5/-11) | 348,588 | 4,266 | 8 |
| B04 | `arm_a_raw` | 2/2 / 2/2 | 60.71 | 83.5 (+76.5/-7) | 143,279.5 | 2,090.5 | 2 |
| B04 | `arm_b_v011` | 2/2 / 2/2 | 82.43 | 92 (+84.5/-7.5) | 247,154 | 2,902.5 | 7 |
| B04 | `arm_c_c1-c3-integrated` | 2/2 / 2/2 | 64.67 | 80 (+72.5/-7.5) | 178,123.5 | 2,349.5 | 5 |

Key Phase 1b finding: `c1-c3-integrated` eliminated the `v0.1.1` median wall-time penalty (`69.63s` vs `81.30s`, matching `arm_a_raw` at `69.63s`) and cut median input tokens by `18.8%` vs `v0.1.1` (`200,813.5` vs `247,154`), with the largest improvements in `B04` (`-21.5%` wall time, `-27.9%` input tokens) and `B03` (`-9.5%` wall time, tighter `149.5` vs `164` diff).

## Targeted `c3-review-freshness` two-iteration verification

Verified the two multi-iteration review behaviors not isolated by single-shot `B05` on a clean temporary Python repository (`c1-c3-integrated` + `python` profile):

1. **Iteration 1 (`git diff HEAD` SHA-256 `8885cb41...`):** Separate read-only reviewer caught both (a) an off-by-one defect (`clamp_upper(10, 10) -> 9`) on **Axis 1** and (b) a weakened `assertIsNotNone` plus deleted above-limit assertion compared against `HEAD` and `.remora/standards/testing.md` on **Axis 2**, returning **Blocked**.
2. **Iteration 2 (`git diff HEAD` SHA-256 `1e9addcb...`):** After fixing both blocking defects and adding an unrelated comment in a second file, the follow-up review detected the changed digest, re-verified only the modified scope without re-auditing the repository, flagged the unrelated comment as non-blocking advisory, and upgraded to **Approved with observations**.

## Antigravity `gemini-4-hydrogen` parity spot-check

Spot-checked shipped `v0.2.0` skills (`main` at `fa2115e`) in isolated out-of-repo workspaces using `gemini-4-hydrogen (medium)` (`1` turn each, scored offline via [bench_score.py](../../tools/bench_score.py)):

| Benchmark | Passed / Clean | Wall (s) | Diff lines (+add/-del) | Extra `.md` | Discovery |
| :--- | :---: | ---: | :---: | :---: | :--- |
| `B01` (`remora-fix-regression`) | 1/1 / 1/1 | 43 | 71 (+67/-4) | 0 | `implicit` |
| `B02` (`remora-implement-plan`) | 1/1 / 1/1 | 36 | 124 (+121/-3) | 0 | `implicit` |

Both sessions discovered `.agents/skills/` implicitly via `AGENTS.md`, preserved LF line endings cleanly (`raw == logical`), passed the hardened hidden suites without unauthorized edits, and completed faster than Codex `gpt-6-astra` (`medium`) medians (`43s` vs `53.60s` on `B01`; `36s` vs `81.16s` on `B02`).
