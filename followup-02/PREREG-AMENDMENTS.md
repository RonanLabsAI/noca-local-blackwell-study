# Amendments to PREREG-FROZEN.md

`PREREG-FROZEN.md` (commit `7440733bbc8edf563e8aca4de208fc904c217b25`, sha256 `91cf0c5ff11e72badaa43cf44fe921c16b69f4212782aea57478e6b2130fc7be`) is not edited. Amendments are appended here, dated, and every one is repeated in `RESULTS.md` under Deviations. All amendments below were written **before any GPU run and before any new result existed**.

## A1 (2026-12-19, pre-GPU): H5 validity condition

The blueprint's H5 has two outcomes (confirmed at gap >= 3 items, killed at B3 loses <= 1). It does not say what happens if the probe is simply too hard for the model even with full history, in which case no gap can appear and "killed" would be an artefact. Rule added: **H5 is interpretable only if A1 (full history) solves >= 8 of 12 probe items** (chance is 2/12). If A1 < 8/12 the H5 verdict is reported as **INCONCLUSIVE (probe not solvable with full history)**, not killed. A gap of exactly 2 items (neither confirmed nor killed by the blueprint wording) is reported as INDETERMINATE. Implemented in `analyze.py`.

## A2 (2026-12-19, pre-GPU): Gemma serving image

The parent launched Gemma-4-31B from image `8e173ec0c091`, which exists only on the Left Station host. Copying it would touch the Left host. Gemma is therefore served on the Right RTX from the image already on the Right host and used for GLM (`d835af2c76ac`, vLLM `0.1.dev26393+gf247de72b`). Same model weights (`nvidia__Gemma-4-31B-IT-NVFP4`), same served name, same context and parser flags. The A0 gate (G4) is the check that this did not move the baseline.

## A3 (2026-12-19, pre-GPU): recovery of Arm 3B launch flags

The blueprint cites `router_trace.jsonl` for Arm 3B. That file is not present in the retained run directory (`runs/leash-gemma4-to-glm53-osworld50/` holds `results.jsonl`, `summary.json` and per-task directories only), so the exact router flags of Arm 3B cannot be read from a log. They are taken from `summary.json` (`default_model = planner_model = leash-router`, 4 workers, 50 tasks), the per-task `agent.toml` (`max_output_tokens = 3072`, `context_window = 32768`, `request_timeout_seconds = 120`, `max_model_requests = 24`, `max_steps = 25`) and the router CLI defaults of the parent: **no `--escalate-vision`, no `--max-history-images`, no `--rescale-weak-coords-1000`** (CoordFix post-dates Arm 3B). A0 runs exactly that. The `summary.json` of Arm 3B shows 687 requests and 410 strong / 277 weak turns, which A0 is compared against descriptively.

## A4 (2026-12-19, pre-GPU): fixed implementation pins

The implementation that will produce every result is pinned by sha256 in `IMPL-PINS.md`, committed before the first GPU run. The pinned files are `scripts/leash_router.py` (additive flags and logging only; A0 mode is byte-identical to the parent router, test `test_off_mode_forwards_byte_identical_to_parent`), the offline tests, the probe, its validator, the analysis script and the driver. Any later change to a pinned file is itself an amendment.

## A5 (2026-12-19, pre-GPU): lease shape

One lease `noca02-right-20261219`, priority P2, exclusive, both Right devices together, TTL 1800 s with a 4-minute heartbeat renew, released through `fleet-claims release` with a cleanup receipt. The claim is attempted only when no other lease holds either Right UUID; nothing is preempted.

## A6 (2026-12-19 12:58 PT, pre-GPU): resumed run, per-device leases
After the 4 h wait ended PARTIAL, the PI's orchestrator released the Right RTX (12:56:34 PT) and ordered a resume with the GB300 claimed later, when Bet 5 w88 ends. A5's single two-device lease is replaced by two P2 exclusive leases, `noca02-right-rtx-20261219` and `noca02-right-gb300-20261219` (each TTL 1800 s, 4-min heartbeat, released with a cleanup receipt). `drive.py` was changed to per-device claim/heartbeat/up/gates/release; no threshold, cell, kill rule or analysis changed. The frozen prereg (commit 7440733) governs. The 4 h stop clock restarts at 12:58 PT for the GB300 only if it is still leased at 4 h after this resume. Gates that need only the RTX (G1-G3 for Gemma) are run before the GB300 is held; G1-G4 are completed when it is.

## A7 (2026-12-19/20, before any cell run): GLM server flags and gate prompt length
Found while bringing up GLM on the Right GB300; none changes a threshold, cell, kill rule or analysis.
- GLM-5.3-Flash needs `VLLM_USE_RUST_FRONTEND=1` (multimodal preprocessing), as in the parent's final launch.
- Default `max_num_seqs` 1024 exceeds the hybrid model's 763 Mamba cache blocks once prefix caching is on; GLM is served with `--max-num-seqs 256` (the harness uses 4 workers).
- The Rust frontend aborted at the default 600 s engine-ready timeout during cold JIT warmup; set `VLLM_ENGINE_READY_TIMEOUT_S=3000` and a persistent `/root/.cache` mount (`/home/exx/noca02-cache`). Startup took 807 s.
- **G1 prompt length.** The prereg's ~3k-token gate prompt shows `cached_tokens == 0` on GLM both times (734-token and 4,763-token prompts), because GLM's hybrid prefix cache only stores state at a coarse stride: measured cached counts are 8,576 at 14,263 tokens and 25,728 at 31,667 tokens (multiples of 8,576), and 0 below that. Prefix caching IS on and `cached_tokens` IS reported (G2 holds). The gate prompt is lengthened to ~14k tokens so G1 and the G3 cold check are meaningful for GLM. Consequence for interpretation: GLM `uncached_tokens` is only partly below `prompt_tokens` for short prompts; the study's primary endpoint is unchanged (`prompt_tokens - cached_tokens` as logged) and `prompt_tokens` is co-primary.

## A8 (2026-12-19 ~17:05 PT, before any further GPU work): A0 accepted as the within-study baseline; A0r noise control
Relayed by the master orchestrator as the PI's (Stephen J. Ronan, MD) decision of ~16:58 PT, route `rt-20261220005920-4fecda`.
- **G4 failed, stated plainly.** A0 scored **41/50** against the frozen band 37 +-3 (34..40). False-DONE (0) and GB300 Wh (219.5, within 15% of 204.6) passed. The original rule was to stop; this amendment overrides that stop on the PI's decision.
- **The PI accepts this A0 (41/50 on the current stack) as the within-study baseline for every H1-H6 comparison.** "A0" in prereg C.6 means this measured run, as it already did.
- **Why the band was too narrow.** +-3 passes is about +-1 binomial SD (sqrt(50 x 0.74 x 0.26) = 3.1), so it could not separate stack drift from run-to-run noise.
- **The parent baseline of 37/50 is kept only for comparing back to the parent study.** It is not a threshold for any cell.
- **A0r.** A repeat of A0 (identical router flags and servers) is run at the END of the grid (after the probes and S1) as a noise control. If A0 and A0r differ by more than 6 passes (about 2 SD), `RESULTS.md` must state that the comparisons are **noise-limited**. A0r is not a treatment arm and carries no kill rule.
- **Kill lines, thresholds, cells, order and analysis are otherwise unchanged** (PREREG-FROZEN.md, commit 7440733). Cell order: A1, B3, C1, C2, D1, D2, B2, B1 (prereg C.5), then probe A1 / B3 / caption, then S1 if feasible, then A0r. G3 cold start applies to every cell.
- Implementation: `drive.py` gains cell `A0r`; `analyze.py` reports A0 vs A0r. No change to the router, tests or probe.
