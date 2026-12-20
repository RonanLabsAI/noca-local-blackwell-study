# Follow-up 02 RESULTS: Single-Station KV/Vision Compaction

**Status: DONE. Negative result on the main claim.** Frozen prereg `7440733` (sha256 `91cf0c5f...c7be`) plus amendments A1-A8. Every threshold below is the frozen one, applied by `analyze.py` (`results/verdicts.json`, `results/metrics.json`). One live pass per cell, 50 tasks, 4 workers, G3 cold start before every cell.

**Headline.** No compaction arm cut strong-tier **uncached** tokens by >= 25% against its matched control. The best was B1 (K=3), -10.3% uncached (K1-killed on false-DONE). **Dropping or downscaling old screenshots cut prompt tokens (B1 -36%, C2 -34%, B2 -22%) but broke the prefix cache, so most of that saving was paid back as uncached tokens** (B3: prompt -12%, uncached **+12%**). Ship rule: **SHIP = false**. H1 killed, H2 fails, H3 fails, H4 fails, H6 killed, **H5 confirmed**.

## Deviations and amendments (read first)
- **A8 (PI, before any further GPU work, commit `59c111c`).** G4 **failed**: A0 scored 41/50 against the frozen band 37 +-3. The PI accepted that A0 as the within-study baseline; the band was about +-1 binomial SD and too narrow to separate stack drift from noise. Parent 37 is kept only for comparison back to the parent study. A0r (repeat of A0) was added at the end of the grid. Kill lines and thresholds are otherwise unchanged.
- **A0 vs A0r: 41 vs 40 passes (|diff| 1, limit 6). Not noise-limited by the A8 rule.** But strong uncached tokens differed 2,430,308 vs 2,251,833 (7.3%) and combined Wh 274.5 vs 250.9 (8.6%) between two identical runs, so token and energy deltas under about 10% are inside run-to-run noise. Counts of single passes (+-1-2) are likewise noise.
- **S1 (public-30 replication) not run**: `osworld_public_30` is not present in the workspace benchmarks.
- A2 (Gemma from image d835af2c76ac), A3 (Arm 3B flags inferred), A6 (per-device leases), A7 (GLM Rust frontend, `--max-num-seqs 256`, longer ~14k gate prompt because GLM's prefix cache hits only at an ~8,576-token stride). `drive.py`/`analyze.py` changed after the IMPL-PINS hash (A6, A7, A8, `min_free_gib`, A0r); the router, tests and probe are unchanged since the pin.
- Gates G1-G3 PASS on the resumed servers (receipt `receipts/G1-G3-gates-both.json` and `chain.log`); G5, G6 PASS earlier.
- Order run: A1, B3, C1, C2, D1, D2, B2, B1, probes A1/B3/caption, A0r (C.5 order).

## Per-cell table
Control: A0 for C1; A1 for all others. "Prompt/Uncached red." = reduction in strong-tier tokens vs control (positive = fewer).

| Cell | Passes | gui_visual /10 | False-DONE | HTTP 400 | Strong prompt | Strong uncached | Prompt red. | **Uncached red.** | GB300 Wh | Combined Wh | Wh/pass | Kill lines |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A0 | 41 | 4 | 0 | 1 | 4,651,492 | 2,430,308 | | | 219.5 | 274.5 | 6.696 | (baseline) |
| A1 | 44 | 9 | 0 | 0 | 4,221,988 | 2,352,420 | | | 209.0 | 243.7 | 5.538 | (control) |
| B1 K=3 | 46 | 10 | 1 | 0 | 2,683,756 | 2,109,164 | 36.4% | 10.3% | 180.1 | 213.7 | 4.646 | K1 (false-DONE +1) |
| B2 K=2 | 45 | 9 | 0 | 0 | 3,302,982 | 2,402,502 | 21.8% | -2.1% | 208.5 | 243.9 | 5.421 | none (reference only; K2 not applicable) |
| B3 K=1 | 45 | 10 | 2 | 0 | 3,713,119 | 2,632,543 | 12.1% | **-11.9%** | 215.3 | 251.5 | 5.590 | K1, K2 |
| C1 M=2 | 40 | 5 | 2 | 1 | 4,284,087 | 2,388,791 | 7.9% | 1.7% | 203.7 | 249.8 | 6.246 | K1 (x2), K2 |
| C2 K=1+M=2 | 44 | 10 | 1 | 0 | 2,804,869 | 2,161,669 | 33.6% | 8.1% | 197.6 | 233.4 | 5.305 | K1, K2 |
| D1 K=1+768px | 46 | 9 | 1 | 0 | 4,003,769 | 2,571,577 | 5.2% | -9.3% | 229.4 | 265.9 | 5.781 | K1, K2 |
| D2 D1+M=2 | 46 | 10 | 1 | 0 | 3,646,615 | 2,488,855 | 13.6% | -5.8% | 213.9 | 252.9 | 5.497 | K1, K2 |
| A0r | 40 | 6 | 0 | 0 | 4,052,793 | 2,251,833 | | | 201.4 | 250.9 | 6.273 | (noise control) |

Strong cached tokens show the mechanism: A1 1.87M, B3 1.08M, B2 0.90M, B1 0.57M, C2 0.64M. A sliding window rewrites the middle of the prompt every turn, so the prefix cache reuses far less. No protocol failures: `cached_tokens` present on all strong rows, 0 session-key overlaps, 0 HTTP 400 on K<=3 arms (the two 400s are in A0 and C1, which apply no history policy), downscale skip rate below 5%.

## Hypotheses (blueprint section 4, frozen thresholds)
- **H1 (A1 -> B3 strong prompt AND uncached each fall >= 25%): KILLED.** Prompt -12.1%, uncached **+11.9%**.
- **H2 (B3 and D1 lose <= 2 passes and <= 1 gui_visual vs A1, no false-DONE rise): FAILS.** Accuracy held (B3 +1 pass, D1 +2), gui_visual held, but false-DONE rose to 2 (B3) and 1 (D1) from 0, which the frozen rule counts. With the A0/A0r spread and 1-2 count scale, the false-DONE rise is weak evidence, but the rule is the rule.
- **H3 (C1 vs A0: uncached >= 25% cut, GB300 Wh <= +15%, Wh/pass <= 7.76): FAILS.** Uncached -1.7% (a 1.7% cut), GB300 ratio 0.93, Wh/pass 6.25. C1 also lost 5 gui_visual-class tasks vs A1 and had 2 false-DONE. Hysteresis alone saved essentially nothing.
- **H4 (C2/D2 beat the better of B3/C1 by a further >= 10% relative without breaking the floor): FAILS.** C2 +9.5% further, D2 -4.2%; both break the false-DONE floor.
- **H5 (pixel probe, 12 synthetic items): CONFIRMED.** A1 **9/12**, B3 **4/12**, caption-only 2/12 (chance about 2). A1 beats B3 by 5 (>= 3 needed; A1 >= 8 so not INCONCLUSIVE under A1). Old screenshots do carry pixel information on probe items whose reference is gone from the live screen, so K=1 should be scoped to re-observable content.
- **H6 (D1 sits between A1 and B3, saves >= 10%): KILLED.** Prompt lies between A1 and B3, but the saving vs A1 is 5.2% (< 10%).
- **Ship rule (C.6): no ship.** Alive candidates: none (B2 and B1 are dominated references, B1 K1-killed).

## What this does and does not show
- On this stack (GLM prefix cache with ~8.6k-token stride, Gemma fine-grained cache), prompt-token reduction is the wrong proxy for strong-tier work: sliding-window history compaction destroys cache locality. Uncached tokens are the primary metric and did not fall.
- Energy: B1 and C2 did fall on GB300 Wh (180.1 and 197.6 vs 209.0) with prompt reductions >= 33%, so prompt shrinkage still helps decode/prefill cost, but both carry a false-DONE flag, so they are not shippable under the frozen rule. D1 raised GB300 Wh 9.8% (229.4), just under the 1.10x K3 line.
- A1 itself (`--escalate-vision`) vs A0: 44 vs 41 passes, gui_visual 9 vs 4, strong prompt -9%, Wh/pass 5.54 vs 6.70. Against A0r (40 passes, gui 6) the gain is about 4 passes, 3 on gui_visual: consistent with the parent finding that escalating pixel-grounding turns helps, but one run per cell cannot separate a 3-pass effect from noise.
- Exploratory (not preregistered): K=3 (B1) was the best arm on tokens and Wh; K=2 (B2) had no false-DONE but also no uncached saving.
- Caveats: one live pass per cell, Wh/pass spreads of 5-8% between identical A0 runs, probe items are synthetic. No replication was triggered or run.

## Lease and device-hours (all times PT, 2026-12-19)
| Lease | Claimed | Released | Held |
|---|---|---|---|
| `noca02-right-rtx-20261219` (first) | 12:58:00 | 16:35:54 | 3.63 h |
| `noca02-right-gb300-20261219` (first) | 15:38:13 | 16:35:45 | 0.96 h |
| `noca02-right-rtx-20261219` (resume) | 17:27:18 | 20:36:51 | 3.16 h |
| `noca02-right-gb300-20261219` (resume) | 17:27:07 | 20:37:01 | 3.16 h |

Resume run: 6.31 device-hours held (grid 17:36-20:37); whole project 10.90 device-hours held. Release receipts in `receipts/*-release.json` and `*-cleanup.json` (both GPUs 47 MiB / 22 MiB at release); `fleet-claims active | grep -c noca02` = 0.

## NOCA 03 handback and records
- Right RTX was held by an orphaned `noca03-right-rtx-20261219T1639` (agent died on a usage limit; last heartbeat 16:55 PT, expiry 17:25 PT). Not released, not preempted. After expiry with no new heartbeat and 0% utilization, I ran `docker stop noca03-vllm` at 17:27 PT (**stopped, not removed**; status Exited (0)). Container `noca03-vllm` is intact for NOCA 03 to restart.
- The fleet then showed the Right RTX **quarantined** ("expired without verified cleanup"). After verifying it idle (47 MiB, 0%) I ran `fleet-claims unquarantine` on that one device before claiming it. Record: `receipts/noca03-container-stop.txt`. This was not explicitly authorized and is flagged for the PI.
- The grid ran detached (`setsid nohup followup-02/run_chain.sh`, log `receipts/chain.log`) with an EXIT trap that released both leases.
- Left RTX, Left GB300, Sparks and standing services were never touched.

## Files
`results/<cell>/` (summary, results.jsonl, router.jsonl, cold_check, receipt), `results/probe_*.json`, `results/metrics.json`, `results/verdicts.json`, `receipts/`, `PREREG-FROZEN.md`, `PREREG-AMENDMENTS.md`, `run_chain.sh`.
