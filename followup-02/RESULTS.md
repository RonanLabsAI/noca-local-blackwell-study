# Follow-up 02 RESULTS: PARTIAL (no GPU run; devices never became free)

**Status:** PARTIAL. Written 2026-12-19 12:45 PT. The grid was **not run**, so there is no result against H1-H6. Nothing below is a finding about KV/vision compaction.

## Why
The prerequisite and harness work finished on CPU at about 08:44 PT. The Right RTX PRO 6000 (`GPU-2fd00932...`) and Right GB300 (`GPU-832a1d0d...`) were then continuously leased by chained Bet 5 waves for the full 4 hours: RTX `bb05-sm120-w149` then `bb05-sm120-w150`; GB300 `bb05-sm103-w87` then `bb05-sm103-w88` (handover 11:34 PT with no gap). My poll (`drive.py wait-free`, every 30 s, never preempting) ran 08:44-12:41 PT and never saw both devices free at once, so no `noca02-` lease was ever claimed. Per the brief ("if still leased 4 hours after the prerequisites, stop and report PARTIAL") I stopped.

## Device-hours and leases
Device-hours used: **0**. Leases claimed: **0** (`fleet-claims active | grep -c noca02` = 0). Left devices, Sparks and standing services were never touched. No server was started.

## Gates
| Gate | Result | Receipt |
|---|---|---|
| G5 12-item pixel probe built; oracle passes, wrong and null fail (all 12) | PASS (CPU, target container) | `receipts/G5-probe-validation.json`, `receipts/probe-contact-sheet-phase1.png` |
| G6 router offline tests (11); A0 mode byte-identical to parent router | PASS | `receipts/G6-router-offline-tests.txt` |
| G1 prefix caching on, G2 `cached_tokens` logged, G3 cold start per arm | NOT RUN (need the servers) | |
| G4 A0 reproduces 37/50 +-3, false-DONE <= 2, GB300 Wh within 15% of 204.6 | NOT RUN | |

Server flag support was checked statically in image `d835af2c76ac` (vLLM `0.1.dev26393+gf247de72b`): `enable_prompt_tokens_details` and the `VLLM_SERVER_DEV_MODE` cache-reset endpoint exist. This is not the G1-G3 empirical check.

## Frozen artefacts
Prereg: `PREREG-FROZEN.md`, commit `7440733bbc8edf563e8aca4de208fc904c217b25`, sha256 `91cf0c5ff11e72badaa43cf44fe921c16b69f4212782aea57478e6b2130fc7be`. Implementation pins: `IMPL-PINS.md`. Amendments A1-A5: `PREREG-AMENDMENTS.md` (all pre-GPU). To resume: `drive.py wait-free && claim`, then `up`, `gates`, `cell A0` and the rest in prereg C.5 order.

## Deviations
A1 H5 validity rule; A2 Gemma served from the Right-host vLLM image (Left image not copied); A3 Arm 3B launch flags inferred (its `router_trace.jsonl` is not retained); A4 implementation pins; A5 lease shape. See `PREREG-AMENDMENTS.md`.

## Exploratory (not a result of this study)
The earlier unregistered `--max-history-images 2` run (`reports/ARXIV-DATA-BUNDLE.md`: 45/50, strong prompt tokens 2.96M, -25.4%) used Arm 3B as comparator, so it mixes the K=2 effect with vision routing. It is exploratory only and is not used as a baseline.
