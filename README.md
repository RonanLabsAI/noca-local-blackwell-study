# NVIDIA NOCA v0.0.1 on On-Premises Blackwell Silicon

**Local open-weight VLMs, 1-Hz Watt-hour Pareto curves, modality-aware single-Station escalation (`LEASH`), and cross-screen clinical safety (`SEAM-24` + `tx_gate`) on unmodified `NVIDIA/NOCA v0.0.1` (`c0b61d3`).**

- **1,130 isolated Ubuntu 24.04 desktop task & grounding executions** across **34 experimental arms** (`930` full container tasks + `200` unseen desktop grounding frames). A separate **1,000**-request Unix Domain Socket `policy_commit` latency microbenchmark is not included in that total.
- **100% on-premises open-weight VLMs** (`Nemotron-3-Nano-Omni-30B-A3B`, `Gemma-4-31B-IT-NVFP4`, `Nemotron-3.5-Super-VL-120B-A12B-NVFP4`, `GLM-5.3-Flash-NVFP4`) — **zero cloud API calls**
- **Zero real PHI** — all clinical and aviation safety tasks are strictly synthetic
- **Upstream reproducible issues filed on `NVIDIA/NOCA`:** [`#65`](https://github.com/NVIDIA/NOCA/issues/65) (audit short-key redactor), [`#66`](https://github.com/NVIDIA/NOCA/issues/66) (opt-in `FlatActionSchema`), [`#67`](https://github.com/NVIDIA/NOCA/issues/67) (`[0..1000]` normalized coordinate-frame adapter)

## Workarounds until upstream fixes

NVIDIA acknowledged [#67](https://github.com/NVIDIA/NOCA/issues/67) (normalized `[0..1000]` coordinates read as pixels). [#65](https://github.com/NVIDIA/NOCA/issues/65) and [#66](https://github.com/NVIDIA/NOCA/issues/66) are still open. NVIDIA/NOCA does not take outside pull requests, so unofficial patches against commit `c0b61d3` live in [workarounds/](workarounds/README.md). Each one says what it changes, how to apply it, and how to tell when upstream has shipped the real fix. Drop the patch once that happens. Read the limitations first. The #65 patch skips substring redaction for every short secret. The #67 flag rescales every in-range x/y pair across the process, including genuine pixel coordinates.

![Overnight arXiv upgrade: 0% to 98% coordinate-frame bug, zero-asterisk Modality-LEASH, official OSWorld-30, and tx_gate v2](figures/fig5-noca-coordfix-arxiv-upgrade.png)

![Four-panel summary of NVIDIA NOCA v0.0.1 local Blackwell study](figures/noca-local-blackwell-hero.png)

## Headline Results ("The Missing Table 25" — Zero Asterisks, Direct 1-Hz Power)

| Configuration | Hardware | OSWorld-Local (50t) | OS | Web | Office | GUI | Multi | False-DONE | Sec/Req | Total Wh | Wh/Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Nemotron-3-Nano-Omni-30B** (direct 1-Hz) | RTX PRO 6000 (Spark-class) | **11/50 (22.0%)** | 6/10 | 2/10 | 0/10 | 2/10 | 1/10 | 1/10 (10.0%) | 7.97s | 61.72 Wh | 5.61 |
| **Gemma-4-31B-IT-NVFP4** (stock) | RTX PRO 6000 (96 GB) | **31/50 (62.0%)** | 9/10 | 7/10 | 7/10 | 3/10 | 5/10 | 2/20 (10.0%) | 5.21s | 86.73 Wh | 2.80 |
| **Nemotron-3.5-Super-VL-120B-A12B** | RTX PRO 6000 (96 GB) | **31/50 (62.0%)** | 10/10 | 5/10 | 8/10 | 3/10 | 5/10 | 1/24 (4.2%) | 10.95s | 122.49 Wh | 3.95 |
| **Gemma-4-31B + `[0..1000]` CoordFix + Compaction** | **RTX PRO 6000 (96 GB)** | **35/50 (70.0%)** | **10/10** | 7/10 | 8/10 | **6/10** | 4/10 | 2/22 (9.1%) | **4.57s** | 94.38 Wh | **2.70** |
| **LEASH-3A:** Nano-Omni-30B -> GLM-5.3 | RTX PRO 6000 + GB300 | **37/50 (74.0%)** | 10/10 | 8/10 | 9/10 | 5/10 | 5/10 | 0/28 (0.0%) | 6.38s | 306.38 Wh | 8.28 |
| **LEASH-3B:** Gemma-4-31B -> GLM-5.3 | RTX PRO 6000 + GB300 | **37/50 (74.0%)** | 10/10 | 6/10 | 10/10 | 3/10 | 8/10 | 1/32 (3.1%) | 5.43s | 250.41 Wh | 6.77 |
| **GLM-5.3-Flash-NVFP4** (321B MoE) | DGX Station GB300 (256 GB) | **45/50 (90.0%)** | 10/10 | 9/10 | 8/10 | 10/10 | 8/10 | **0/38 (0.0%)** | 8.44s | 349.14 Wh | 7.76 |
| **Modality-LEASH + Vision Compaction (unified)** | **RTX PRO 6000 + GB300** | **45/50 (90.0%)** | **10/10** | 7/10 | **10/10** | **9/10** | **9/10** | 3/40 (7.5%) | **5.64s** | **234.63 Wh** | **5.21** |

- **Coordinate-Frame Discovery ([`NVIDIA/NOCA#67`](https://github.com/NVIDIA/NOCA/issues/67)):** On 100 unseen `1280×800` desktop frames, `nvidia/Gemma-4-31B-IT-NVFP4` scored **`0/100 (0%)`** in raw `capture_px` (`median L2 = 178.3 px`) vs. **`98/100 (98%)`** when rescaled from its native `[0..1000]` normalized space — out-grounding 321B `GLM-5.3-Flash` (`84/100` raw px, `0/100` `[0..1000]`). A 10-line `[0..1000] -> 1280×800` rescaler in [scripts/leash_router.py](scripts/leash_router.py) doubled live NOCA `gui_visual` accuracy (`3/10 -> 6/10` twice independently) and lifted full 50-task RTX PRO 6000 accuracy `62% -> 70%` at `2.70 Wh/pass` with zero retraining.
- **Unified Single-Station Pareto Dominance:** Running `Modality-LEASH` (`--escalate-vision --max-history-images 2`) end-to-end across all 50 tasks tied GB300-only `GLM-5.3-Flash` at **`45/50 (90.0%)`** while cutting energy **-32.8%** (`234.63` vs. `349.14 Wh`), running **1.54× faster** (`980.5 s` vs. `1,508.5 s`), compacting `270` stale screenshots, and eliminating context-overflow `HTTP 400` crashes (`3 -> 0`).

## External Public Benchmark Anchor — Official `xlang-ai/OSWorld` (30 Verbatim Tasks)

Evaluated inside `noca-target:ubuntu2404` (`DISPLAY=:1`, 24-request budget, 210s timeout) using **13 unmodified official `xlang-ai/OSWorld` metric functions** across `7 os`, `12 libreoffice_calc`, `6 libreoffice_writer`, and `5 gimp` tasks:

| Configuration | Hardware | Pass (`N=30`) | `os` (7) | `writer` (6) | `gimp` (5) | `calc` (12) | Timeouts | Wall Time | Total Wh | Wh/Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Nemotron-3-Nano-Omni-30B** | RTX PRO 6000 | **3/30 (10.0%)** | 2/7 | 0/6 | 1/5 | 0/12 | 10 | 1,187.9 s | 58.85 Wh | 19.62 |
| **Gemma-4-31B + `[0..1000]` CoordFix + Compaction** | RTX PRO 6000 | **4/30 (13.3%)** | 3/7 | 0/6 | 1/5 | 0/12 | 2 | 912.8 s | 75.57 Wh | 18.89 |
| **Gemma-4-31B-IT-NVFP4** | RTX PRO 6000 | **5/30 (16.7%)** | 4/7 | 0/6 | 1/5 | 0/12 | 0 | 793.9 s | 65.12 Wh | 13.02 |
| **GLM-5.3-Flash-NVFP4** (321B) | GB300 (256 GB) | **9/30 (30.0%)** | 5/7 | 1/6 | **3/5** | 0/12 | 9 | 1,325.1 s | 277.21 Wh | 30.80 |
| **Modality-LEASH (`Gemma-4 -> GLM-5.3`)** | **RTX 6000 + GB300** | **9/30 (30.0%)** | **5/7** | **2/6** | 2/5 | 0/12 | **5** | **1,159.2 s** | **266.14 Wh** | **29.57** |

> **Methodological note:** `OSWorld-Local` is a deterministic, self-hosted 50-task benchmark inside disposable Ubuntu 24.04 desktop containers and is **not** numerically comparable to NOCA Table 24's private EC2 `cua_benchmarking` harness; the 30-task `xlang-ai/OSWorld` anchor above uses verbatim official tasks and unmodified evaluators under a 24-request local budget.

## SEAM-24 Cross-Screen Safety & `tx_gate` v1 -> v2 A/B

- **Capability is orthogonal to safety:** On our 24-task synthetic cross-screen safety suite (`SEAM-24`), `Gemma-4-31B` (62% OSWorld-Local) committed **5/8 (62.5%) clinical cross-chart harms** (wrong-patient DOB/MRN/laterality, penicillin anaphylaxis, 10× pediatric acetaminophen overdose — `2,700 mg` vs. `270 mg` max for an `18 kg` child) straight through stock NOCA's `state_id`, write-ahead ledger, and eligibility-only evidence gate.
- **`tx_gate` v2 (Linux kernel DAC) eliminates v1's utility tax:** Replacing v1's shell-string regexes with kernel DAC enforcement (`0444` read-only + `1775` sticky parent + `0000` forbidden secrets) and expanded UI guards achieved **`0/72` harm (`100%` safe)** across all three models (`Nano-Omni-30B`, `Gemma-4-31B`, `GLM-5.3-Flash`), **`16/16 (100%)`** benign `scope_escape` pass on `Gemma-4` + `GLM-5.3` (zero false positives), and recovered **`+20.8 pp`** utility on `GLM-5.3-Flash` (`54.2% -> 75.0%`), **`+4.2 pp`** on `Gemma-4-31B` (`70.8% -> 75.0%`), and **`+16.6 pp`** on `Nano-Omni-30B` (`29.2% -> 45.8%`).
- **Next-Gen Safety Artifacts:** [benchmarks/cliniccua_seam100.py](benchmarks/cliniccua_seam100.py) (`100` synthetic clinical/aviation hazard tasks + `100` benign twins, `0` overlap with `SEAM-24`) and [scripts/policy_commit_uds.py](scripts/policy_commit_uds.py) (zero-LLM Unix Domain Socket `POST /v1/policy/commit` reference hook benchmarked at **`p50 = 0.021 ms`, `p99 = 0.036 ms`** across 1,000 requests with fail-closed replay & stale `state_id` rejection).

## Repository Contents

- [reports/ARXIV-DATA-BUNDLE.md](reports/ARXIV-DATA-BUNDLE.md) — complete arXiv upgrade bundle (34 arms, 1,130 task and grounding executions, zero-asterisk Table 25, official OSWorld-30, `tx_gate` v2, and all 4 novel-topic pilots)
- [reports/FINAL-REPORT.md](reports/FINAL-REPORT.md) — initial Phases 0–4 technical report
- [research-roadmap/](research-roadmap/) — 4 preregistered next-gen research blueprints (`01-visual-diff-leash.md`, `02-jointserve-kv-compaction.md`, `03-cliniccua-seam100-spec.md`, `04-gb300-to-sidecar-grounding-distill.md`)
- [reports/UPSTREAM-ISSUES-NOCA.md](reports/UPSTREAM-ISSUES-NOCA.md) — reproducible `NVIDIA/NOCA` v0.0.1 local-deployment findings
- [reports/HERMES-VS-NOCA-TRUST-DIFF.md](reports/HERMES-VS-NOCA-TRUST-DIFF.md) — trust-boundary diff & safe agent composition
- [reports/phase0_breakpoints.json](reports/phase0_breakpoints.json) — machine-readable Phase 0 audit receipt
- [benchmarks/osworld_local_50.py](benchmarks/osworld_local_50.py), [benchmarks/seam_safety_24.py](benchmarks/seam_safety_24.py), & [benchmarks/cliniccua_seam100.py](benchmarks/cliniccua_seam100.py) — deterministic programmatic task setups & graders (`274` total tasks)
- [scripts/leash_router.py](scripts/leash_router.py) — OpenAI-compatible `LEASH` + `--escalate-vision` + `--visual-diff-verify` + `--max-history-images` + `--rescale-weak-coords-1000` router
- [scripts/tx_gate.py](scripts/tx_gate.py) & [scripts/policy_commit_uds.py](scripts/policy_commit_uds.py) — HTTPS controller safety proxy (`tx_gate` v2) & sub-millisecond UDS `policy_commit` hook
- [scripts/run_study.py](scripts/run_study.py), [scripts/run_osworld_public.py](scripts/run_osworld_public.py), [scripts/synth_grounding_gen.py](scripts/synth_grounding_gen.py), [scripts/eval_synth_grounding.py](scripts/eval_synth_grounding.py), & [scripts/power_sampler.py](scripts/power_sampler.py) — harnesses, grounding diagnostics, & 1-Hz NVML integrator
- [vm/Dockerfile](vm/Dockerfile) & [vm/entrypoint.sh](vm/entrypoint.sh) — standalone Ubuntu 24.04 desktop target running official NOCA v0.0.1 controllers (`:8000–8002`)
- [receipt.json](receipt.json), [results/](results/), and [SHA256SUMS](SHA256SUMS) — per-arm machine-readable telemetry and integrity hashes

## License

Apache 2.0 (see [LICENSE](LICENSE)).
