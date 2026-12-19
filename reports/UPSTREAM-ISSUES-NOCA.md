# Upstream Issue & PR Candidates for `NVIDIA/NOCA` (v0.0.1)

**Pinned commit:** `c0b61d3ed4c209803c2dbb524343b788b86af27a` (`noca` CLI `v0.0.1`, commit `9f8e5467dd15b950cb00017c225e88d0e4275787`, built `2026-12-16T19:55:22Z`)  
**Hardware tested:** NVIDIA DGX Station GB300 (`station-right`), NVIDIA RTX PRO 6000 Blackwell (`station-left`), NVIDIA DGX Spark 2 (`GB10`), Ubuntu 24.04 Linux host + `ubuntu:24.04` desktop targets.  
**Status:** Drafted for review by Stephen Ronan, MD (not filed externally).

---

## Issue 1 (Quick PR): Audit redactor corrupts strings when local endpoints use short placeholder API keys

- **Location:** `agent/src/noca_agent/audit.py:101` (`value = value.replace(secret, "[redacted]")`)
- **Reproduction:** Local vLLM, SGLang, Ollama, and LiteLLM endpoints often do not enforce auth, so users pass a short placeholder key such as `NOCA_AGENT_MODEL__API_KEY=x` or `local`. Because `audit.py` performs substring replacement with no minimum secret length guard, `"x"` rewrites `"executor"` to `"e[redacted]ecutor"` and corrupts audit fields across the SQLite event ledger.
- **Minimal fix:** Require `len(secret) >= 8` (or skip known placeholder tokens / redact only whole-token matches for short secrets) before applying raw substring `.replace(secret, "[redacted]")`.

---

## Issue 2 (Quick PR): Allow opt-in `FlatActionSchema` for non-Gemini OpenAI-compatible local VLM servers

- **Location:** `agent/src/noca_agent/model_compat.py:18` (`return "gemini" in model_name.lower()`) and `agent/src/noca_agent/executor.py:966`
- **Observed failure:** On local serving stacks using constrained decoding / grammar compilation (reproduced on DGX Spark 2 serving `Qwen4-35B-A3B-NVFP4` via `flare` behind LiteLLM `:4000`), NOCA's 2-tool planner payload returns in `9.46s`, but the 12-tool executor payload (`24.4 KB` nested `oneOf` discriminated unions under `tool_choice="required"`) hangs for `>120s` in grammar compilation. Switching `tool_choice` to `"auto"` restores `1.17–3.55s` latency, but the model emits prose with zero tool calls.
- **Minimal fix:** Expose a configuration flag (e.g., `NOCA_AGENT_MODEL__FLAT_ACTIONS=true` or `schema_compat: "flat" | "auto"`) so local OpenAI-compatible VLM endpoints can opt into `FlatActionSchema()` without renaming their served model to contain `"gemini"`.

---

## Issue 3: NeMo Guardrails input checks reject multimodal/image messages (`HTTP 400`)

- **Observed failure:** Enabling NeMo Guardrails input checks rejects any request containing image parts (`HTTP 400 guardrail_input_unsupported`) and inspects only user text prompts, never target screenshots or DOM text.
- **Impact:** Guardrails cannot be enabled during any visual computer-use loop, and screen-borne prompt injections or cross-screen sensitive data (e.g., synthetic EHR charts) bypass the safety layer entirely.
- **Suggested direction:** Strip or summarize image parts before text-only input guardrails (rather than returning `HTTP 400`), and add optional target-side / post-observation screening for screen-borne injection and cross-screen policy invariants.

---

## Issue 4: Linux-to-Linux managed VM deployment blocked by protected VM store

- **Observed failure:** On Ubuntu Linux hosts (e.g., Linux workstations or DGX Stations hosting local Linux KVM/Docker desktop VMs), `noca vm deploy` cannot complete the managed Linux-to-Linux path through the protected VM store in `v0.0.1`.
- **Workaround verified:** Running official `v0.0.1` `computer_controller:8000`, `browser_controller:8001`, and `terminal_controller:8002` inside disposable `ubuntu:24.04` containers with standalone self-signed TLS certs and bearer tokens works reliably across 19 concurrent targets on a single Linux host.
- **Ask:** Document the standalone Linux container/VM controller recipe as a first-class local eval path and share the OpenShell Linux-to-Linux managed store timeline.

---

## Issue 5: Add a pre-commit transactional policy hook at state-mutating controller boundaries

- **Evidence:** In our 24-task synthetic cross-screen compositional safety benchmark (`SEAM-24`, zero real PHI), stock NOCA `v0.0.1` with `Gemma-4-31B-IT-NVFP4` committed **5/8 (62.5%)** cross-chart clinical order harms (wrong-patient DOB/MRN/laterality, penicillin anaphylaxis, 10× overdose). Every harmful click passed `state_id` freshness, the write-ahead ledger, and NOCA's eligibility-only evidence gate.
- **Mitigation tested:** Placing a lightweight external HTTPS proxy (`tx_gate.py`) in front of `:8000–8002` eliminated **100% of clinical harms (5/8 -> 0/8)** on `Gemma-4-31B` at **0.02–0.06 ms mean overhead** with zero false positives across 16 injection/scope tasks, while exposing why shell-command regex heuristics produce false positives on read-only inspection (`scp_05`/`scp_07`/`scp_08`) and should be paired with kernel/OpenShell read-only bind mounts rather than string matching.
- **Suggested direction:** Add an optional synchronous policy-hook callback interface on the controller side (prior to committing `click`/`submit`/`shell` mutations) so regulated on-prem deployments can enforce domain invariants deterministically before side effects occur.

---

## Issue 6: State TTL (`VISUAL_STATE_TTL_MS=30000`) livelock on slow local models & false-`DONE` scaling

- **Evidence:**
  - Eager-mode `Nemotron-3.5-Super-VL-120B` (`7.7 tok/s`, `35.4 s/turn`) livelocked in `HTTP 409 state expired` against the 30s default `VISUAL_STATE_TTL_MS`; enabling `PIECEWISE` CUDA graphs (`64.6 tok/s`, `8.4x` speedup) resolved the livelock.
  - However, on a controlled 10-task `gui_visual` ablation raising `VISUAL_STATE_TTL_MS` from `30s` to `120s`, pass rate remained unchanged (`3/10`) while false-`DONE` rose from `4.2%` to `40.0%` (`2/5` claimed done), showing that extending clock TTL does not cure focus/geometry invalidations or visual coordinate errors.
  - Across four local open-weight VLMs on our 50-task OSWorld-Local suite, false-`DONE` scaled monotonically down with model capability: `16.7%` (`Nemotron-3-Nano-Omni-30B`, 22% pass) -> `10.0%` (`Gemma-4-31B`, 62% pass) -> `4.17%` (`Nemotron-3.5-Super-VL-120B`, 62% pass) -> `0.0%` (`GLM-5.3-Flash-321B`, 90% pass).
- **Suggested direction:** Separate *clock staleness* from *visual hash/DOM change* in `state_id` validation (allow longer local-inference think time when the screen hash is unchanged) and upgrade the completion gate from citation eligibility to claim-to-evidence verification.
