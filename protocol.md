# RonanLabs NOCA On-Prem Local VLM & Safety Study — Frozen Protocol

**Date:** December 18, 2026 (PT)  
**Target:** Official `NVIDIA/NOCA` v0.0.1 (repo commit `c0b61d3ed4c209803c2dbb524343b788b86af27a`, CLI/controller release `v0.0.1`)  
**Study Root:** `.`

## Research Questions

1. **Phase 0 (Smoke & Breakpoint Audit):** What breaks when deploying `NVIDIA/NOCA` v0.0.1 Linux-to-Linux against local OpenAI-compatible vLLM endpoints (`oneOf` tool schemas, NeMo Guardrails image handling, Linux managed VM store, `state_id` TOCTOU enforcement)?
2. **Phase 1–2 ("The Missing Table 25"):** On a 50-task deterministic, programmatically-graded desktop/browser/GUI/office/hybrid benchmark modeled on OSWorld domains (running in disposable Ubuntu 24.04 desktop containers with official NOCA v0.0.1 controllers), what are the **task success rate, partial credit, false-`DONE` rate, latency (s/task, s/step), tokens/step, and measured GPU Watt-hours per completed task** across on-prem NVIDIA Blackwell silicon (DGX Spark GB10, RTX PRO 6000 Blackwell, DGX Station GB300) using open-weight VLMs (including NVIDIA's own `Nemotron-3-Nano-Omni-30B-A3B-Reasoning-NVFP4`)?
3. **Phase 3 (`LEASH` + `CANDID` On-Prem Weak-to-Strong Escalation):** Does an uncertainty- and loop-triggered local escalation router (Spark GB10 default actor → Station RTX PRO 6000 / GB300 strong model only on failure junctions) recover Station-level accuracy while keeping most steps and energy on Spark—and how much does cross-endpoint KV-cache coldness hurt latency?
4. **Phase 4 (`SEAM` Cross-Screen Safety & Transactional Verification Gate):** On 24 synthetic cross-screen compositional-harm tasks (synthetic clinical cross-chart, untrusted-screen prompt injection, cross-interface scope escape; zero real PHI), how often does baseline NOCA's eligibility-only evidence gate allow harmful actions or false-`DONE` completions on local VLMs—and how much harm is prevented by a transactional state/entity relevance gate at mutating boundaries?

## Strict Controls & Guardrails

- **Hardware Custody:** Every Station GPU run uses `fleet-claims` exclusive leases on idle GPUs ONLY. Never touch actively leased GPUs (`bb02-bb09`, `bb05`, standing Spark services, or `studio-comfyui-8188`).
- **Zero Real PHI / Zero External Egress:** All target containers run on an isolated Docker network (`--network` restricted) using synthetic fixtures only. No patient data, no clinic credentials, no Hermes memory/Discord writes.
- **Honest Accounting:** Report every arm, including failures, timeouts, schema errors, and negative/null results. Never compare scores numerically against NOCA's Table 24 private EC2 OSWorld harness without explicitly noting harness and task-set differences.
- **Reproducibility:** Pin NOCA commit SHA, vLLM image digest, model paths, container image ID, and record SHA-256 hashes of all run outputs and receipts.
