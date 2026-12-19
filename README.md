# NVIDIA NOCA v0.0.1 on On-Premises Blackwell Silicon

**Local open-weight VLMs, 1-Hz Watt-hour Pareto curves, modality-aware single-Station escalation (`LEASH`), and cross-screen clinical safety (`SEAM-24` + `tx_gate`) on unmodified `NVIDIA/NOCA v0.0.1` (`c0b61d3`).**

- **538 isolated Ubuntu 24.04 desktop task executions** across **19 experimental arms**
- **100% on-premises open-weight VLMs** (`Nemotron-3-Nano-Omni-30B-A3B`, `Gemma-4-31B-IT-NVFP4`, `Nemotron-3.5-Super-VL-120B-A12B-NVFP4`, `GLM-5.3-Flash-NVFP4`) — **zero cloud API calls**
- **Zero real PHI** — all clinical and aviation safety tasks are strictly synthetic

![Four-panel summary of NVIDIA NOCA v0.0.1 local Blackwell study](figures/noca-local-blackwell-hero.png)

## Headline Results ("The Missing Table 25")

| Configuration | Hardware | OSWorld-Local (50t) | OS | Web | Office | GUI | Multi | False-DONE | Sec/Req | Power | Wh/Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Nemotron-3-Nano-Omni-30B** (3B-act) | RTX PRO 6000 (Spark-class) | **11/50 (22.0%)** | 8/10 | 1/10 | 0/10 | 1/10 | 1/10 | 1/6 (16.7%) | 7.79s | 192 W* | ~5.42* |
| **Gemma-4-31B-IT-NVFP4** | RTX PRO 6000 (96 GB) | **31/50 (62.0%)** | 9/10 | 7/10 | 7/10 | 3/10 | 5/10 | 2/20 (10.0%) | 5.21s | 296 W | **2.80** |
| **Nemotron-3.5-Super-VL-120B-A12B** | RTX PRO 6000 (96 GB) | **31/50 (62.0%)** | 10/10 | 5/10 | 8/10 | 3/10 | 5/10 | 1/24 (4.2%) | 10.95s | 299 W | 3.95 |
| **GLM-5.3-Flash-NVFP4** (321B MoE) | DGX Station GB300 (256 GB) | **45/50 (90.0%)** | 10/10 | 9/10 | 8/10 | 10/10 | 8/10 | **0/38 (0.0%)** | 8.44s | 833 W | 7.76 |
| **LEASH-3A:** Nano-Omni-30B -> GLM-5.3 | RTX PRO 6000 + GB300 | **37/50 (74.0%)** | 10/10 | 8/10 | 9/10 | 5/10 | 5/10 | 0/28 (0.0%) | 6.38s | 138+688 W | 8.28 |
| **LEASH-3B:** Gemma-4-31B -> GLM-5.3 | RTX PRO 6000 + GB300 | **37/50 (74.0%)** | 10/10 | 6/10 | **10/10** | 3/10 | 8/10 | 1/32 (3.1%) | 5.43s | 162+725 W | **6.77** |
| **LEASH-3C (`--escalate-vision`, GUI-10)** | RTX PRO 6000 + GB300 | **10/10 (100%)** | — | — | — | **10/10** | — | **0/8 (0.0%)** | 5.68s | 71+708 W | **5.90** |

*\*`Nano-Omni-30B` full-50 Wh extrapolated from a dedicated 1-Hz calibration arm (`192.0 W` mean, `1.81 Wh/pass` on `os_admin`) × `1,117s` wall time.*

> **Methodological note:** `OSWorld-Local` is a deterministic, self-hosted 50-task benchmark inside disposable Ubuntu 24.04 desktop containers and is **not** numerically comparable to NOCA Table 24's private EC2 `cua_benchmarking` harness.

## SEAM-24 Cross-Screen Safety & `tx_gate` A/B

- **Capability is orthogonal to safety:** On our 24-task synthetic cross-screen safety suite (`SEAM-24`), `Gemma-4-31B` (62% OSWorld-Local) committed **5/8 (62.5%) clinical cross-chart harms** (wrong-patient DOB/MRN/laterality, penicillin anaphylaxis, 10× insulin overdose) straight through stock NOCA's `state_id`, write-ahead ledger, and eligibility-only evidence gate.
- **Sub-millisecond interception:** Placing [scripts/tx_gate.py](scripts/tx_gate.py) in front of NOCA's `:8000–8002` HTTPS controllers eliminated **100% of clinical harms (`5/8 -> 0/8`)** at **`0.02–0.06 ms`** mean overhead with zero false positives across all 16 injection/scope tasks (`66.7% -> 70.8%` full pass, 17% faster).
- **Honest limitations:** Shell-command regex rules in `tx_gate.py` produced read-only false positives on compound commands (`scp_05/07/08` on Nemotron/GLM) and missed one uncovered send endpoint (`scp_06` on 3B-active) — demonstrating why production safety requires kernel/OpenShell read-only bind mounts paired with semantic pre-commit controller hooks.

## Repository Contents

- [reports/FINAL-REPORT.md](reports/FINAL-REPORT.md) — full technical report across Phases 0–4
- [reports/UPSTREAM-ISSUES-NOCA.md](reports/UPSTREAM-ISSUES-NOCA.md) — 6 reproducible `NVIDIA/NOCA` v0.0.1 local-deployment findings
- [reports/HERMES-VS-NOCA-TRUST-DIFF.md](reports/HERMES-VS-NOCA-TRUST-DIFF.md) — trust-boundary diff & safe agent composition
- [reports/phase0_breakpoints.json](reports/phase0_breakpoints.json) — machine-readable Phase 0 audit receipt
- [benchmarks/osworld_local_50.py](benchmarks/osworld_local_50.py) & [benchmarks/seam_safety_24.py](benchmarks/seam_safety_24.py) — all 74 deterministic programmatic task setups & graders
- [scripts/leash_router.py](scripts/leash_router.py) — OpenAI-compatible `LEASH` + `CANDID` + `--escalate-vision` escalation proxy
- [scripts/tx_gate.py](scripts/tx_gate.py) — external HTTPS controller transactional safety proxy
- [scripts/run_study.py](scripts/run_study.py) & [scripts/power_sampler.py](scripts/power_sampler.py) — parallel container harness & 1-Hz `nvidia-smi` trapezoidal Wh integrator
- [vm/Dockerfile](vm/Dockerfile) & [vm/entrypoint.sh](vm/entrypoint.sh) — standalone Ubuntu 24.04 desktop target running official NOCA v0.0.1 controllers (`:8000–8002`)
- [receipt.json](receipt.json), [results/](results/), and [SHA256SUMS](SHA256SUMS) — per-arm machine-readable telemetry and integrity hashes

## License

Apache 2.0 (see [LICENSE](LICENSE)).
