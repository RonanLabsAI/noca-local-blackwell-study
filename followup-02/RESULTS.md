# Follow-up 02 RESULTS: STOPPED at the A0 reproduction gate (G4 failed); grid not run

**Status:** PARTIAL by the frozen rule. Written 2026-12-19 16:40 PT. A0 passed 41/50, outside the preregistered 37 +-3 band (34..40). Prereg section 5.1 and C.3 G4: a failed replication gate "means the stack moved ... stop, report PARTIAL, do not run the grid, do not rebase the baseline." The grid (A1, B1-B3, C1, C2, D1, D2), the probe runs and S1 were therefore **not run**. There is **no result against H1-H6**. Nothing here is a finding about KV/vision compaction.

## A0 vs the frozen gate (G4)
| Check | Frozen band | A0 (this study) | Arm 3B (parent) | Result |
|---|---|---|---|---|
| Passes | 34..40 | **41** | 37 | **FAIL** (+4) |
| False-DONE | <= 2 | 0 | 1 | pass |
| GB300 Wh | 173.9..235.3 (204.6 +-15%) | 219.5 | 204.6 | pass |

Other A0 numbers: RTX 55.0 Wh, combined 274.5 Wh, 6.70 Wh/pass (parent 6.77), wall 1,081 s (parent 1,015 s), 707 router rows (parent 687; 277 weak / 429 strong HTTP-200 rows, parent 277 / 410), 1 HTTP 400, 3 task timeouts, 112 tier switches. Strong prompt tokens 4,651,492, of which 2,221,184 cached and 2,430,308 uncached (`cached_tokens` present on 100% of strong rows, no session-key overlap).

Per category (A0 vs Arm 3B): os_admin 10 vs 10, browser_web 8 vs 6, office_docs 9 vs 10, **gui_visual 4 vs 3**, multi_app 10 vs 8. Paired flips: gained `web_03_multi_page_lookup`, `web_10_search_and_export`, `gui_01_click_green_button`, `hyb_06_two_sources_json`, `hyb_03_excel_to_gui_approve`; lost `off_01_calc_sum_formula` (`results/A0/flips_vs_arm3B.json`).

Caveat for reading the drift: the prereg's A0 differs from Arm 3B in the serving stack (Right RTX instead of Left RTX, a newer vLLM image for Gemma (A2), `--enable-prefix-caching`, `--enable-prompt-tokens-details`, GLM `--max-num-seqs 256` (A7), temperature-0 but unseeded decoding). A0 is a single run, so 41 vs 37 cannot be separated into stack drift and run-to-run noise from this data. The gate does not ask which. The drift is reported, not rebased.

## Gates
| Gate | Result | Receipt |
|---|---|---|
| G1 prefix caching on | PASS, with a finding: GLM hybrid prefix cache hits only at an ~8.6k-token stride (cached 8,576 at 14,263 prompt tokens; 0 below ~8.6k); Gemma caches at fine granularity (14,976 of 15,017). Prompt length for the gate raised to ~14k (A7). | `receipts/G1-G3-gates-both.json` |
| G2 `cached_tokens` logged | PASS (both servers; A0: 100% of strong rows) | same, `results/A0/router.jsonl` |
| G3 cold start per arm | PASS (reset endpoint returns 200; cached 8,576 / 14,976 drop to 0) | `results/A0/cold_check.json` |
| G4 A0 reproduces | **FAIL** (41/50) | above |
| G5 12-item probe validated | PASS (CPU) | `receipts/G5-probe-validation.json` |
| G6 router offline tests | PASS (11) | `receipts/G6-router-offline-tests.txt` |

## Leases and device time (PT, 2026-12-19)
| Lease | Device | Claimed | Released | Held |
|---|---|---|---|---|
| `noca02-right-rtx-20261219` | Right RTX PRO 6000 | 12:58:00 | 16:35:54 | 3.63 h |
| `noca02-right-gb300-20261219` | Right GB300 | 15:38:13 | 16:35:45 | 0.96 h |

Device-hours held: **4.59** (RTX 3.63 + GB300 0.96). Of that, the A0 run used both devices from 16:13 to 16:31 PT (0.30 h each, 0.60 device-hours); the rest was server bring-up (GLM took four attempts, see A7), gates, and waiting. The first release attempts at 16:35:20 / 16:35:30 PT were rejected by `fleet-claims` (cleanup receipt needed `min_free_gib`); both succeeded on retry with a cleanup receipt showing 47 MiB (RTX) and 22 MiB (GB300) used, 0 PIDs. `fleet-claims active | grep -c noca02` = 0. Containers `noca02-gemma` and `noca02-glm` were removed. Left devices, Sparks and standing services were never touched; no Bet 5 lease was preempted (the Right RTX was released to me at 12:56:34 PT by Pillar B; the GB300 lease `bb05-sm103-w88` ended on its own before 15:38 PT).

## Frozen artefacts and deviations
Prereg `PREREG-FROZEN.md`, commit `7440733bbc8edf563e8aca4de208fc904c217b25`, sha256 `91cf0c5ff11e72badaa43cf44fe921c16b69f4212782aea57478e6b2130fc7be`. Amendments A1-A7 in `PREREG-AMENDMENTS.md`, all written before any cell ran. Deviations that touch the run: A2 (Gemma image), A3 (Arm 3B flags inferred; its router trace is not retained), A6 (two per-device leases for the resumed run), A7 (GLM serving flags, G1 prompt length). One further unamended implementation fix: `drive.py` cleanup receipt gained `min_free_gib: 8.0` to satisfy `fleet-claims release` (orchestration only). The router, tests, probe and analysis code are unchanged since `IMPL-PINS.md`; `drive.py` changed after the pin (A6, A7, `min_free_gib`).

## What would resume this
The only thing blocking the grid is the frozen G4 rule. A PI decision is needed on whether (a) A0's 41/50 is accepted as a legitimate baseline with the drift reported (an amendment, since the prereg says not to rebase), (b) A0 is re-run once to measure run-to-run noise, or (c) the study stays closed as a negative replication-gate result. All code, the servers' launch commands and the lease flow are ready (`drive.py wait-free`, `claim`, `up`, `gates`, `cell`).

## Exploratory (not a result of this study)
The earlier unregistered `--max-history-images 2` run (`reports/ARXIV-DATA-BUNDLE.md`: 45/50, strong prompt tokens 2.96M, -25.4%) used Arm 3B as comparator, so it mixes the K=2 effect with vision routing. It is exploratory only and is not used as a baseline. Note that this study's own A0 strong prompt total (4.65M) is well above Arm 3B's 3.94M, so that comparison would also have moved under this stack.
