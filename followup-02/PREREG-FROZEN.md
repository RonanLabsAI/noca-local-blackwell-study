# Follow-up 02 -- Single-Station KV/Vision Compaction: FROZEN PREREGISTRATION

**Status:** FROZEN. Committed before any GPU run. Nothing below may be edited after the commit that carries its sha256; any later change is a dated amendment in `PREREG-AMENDMENTS.md` and is listed in `RESULTS.md` under Deviations.
**Date written:** Sat 2026-12-19, 08:25 PT. No result from any new run had been seen when this was written.
**Branch:** `followup/02-kv-vision-compaction` (base `10405a5`, main of `RonanLabsAI/noca-local-blackwell-study`).
**Authority:** the PI (Stephen J. Ronan, MD) promoted this follow-up to an active lane on 2026-12-19.
**Source blueprint:** `research-roadmap/02-jointserve-kv-compaction.md`, sha256 `7f15755d3e8af0504b9e0686c54e1635f340db3e17175b90cade5a7714c8053c`. Sections 0, 3, 4, 5 and 6 are quoted **verbatim** below (blockquotes). Where this document and a quoted blueprint passage differ, the **quoted passage governs thresholds, cells and kill rules**; Part C only fills gaps and records deviations required by the PI's brief.

---

## Part A. The decision this study may change, quoted from the blueprint

> ## 0. Decision this blueprint is allowed to change
>
> Ship or kill three router-only policies on the existing LEASH proxy, before any NOCA core patch and before any cross-model KV translation attempt:
>
> 1. Sliding-window screenshot drop, `K ∈ {1, 2, 3}`, applied only to the outbound GB300 body.
> 2. Long-edge downscale of historical screenshots, full resolution kept for the newest `K`.
> 3. Turn-stickiness hysteresis, `M ∈ {1, 2, 4}`, so a visual or error escalation stays on GB300 for `M` turns the baseline router would have sent back to the RTX.
>
> Success is a paired improvement on uncached GB300 prompt tokens or on Joules, with a hard accuracy floor. Section 6 is the only decision rule.

PI summary of the claim being tested (2026-12-19 brief): dropping old screenshots (`K=1`) or keeping the GB300 for `M` turns cuts **uncached GB300 prompt tokens by at least 25%**, while losing **no more than 2 of 50 passes**. This is H1 + H2 (compaction) and H3 (hysteresis) below.

## Part B. Frozen design, quoted verbatim from the blueprint

### B.1 Router interventions (blueprint section 3)

> ## 3. Interventions inside `leash_router.py` only
>
> All three edit the **outbound copy** after `decide_route` and before `_forward`. NOCA's stored history stays intact, so a later weak turn still receives the original list unless that arm also compacts the weak body. Primary arms compact **strong forwards only**. The RTX actor keeps full fidelity. That matches the tax: GB300 is the expensive prefill.
>
> Shared instrumentation, added to every JSONL record, including the control arm (otherwise the control is not comparable):
>
> - `session_key` (see below), `turn_index`
> - `tier_baseline`, `reason_baseline` from today's `decide_route`, then `tier`, `reason` after hysteresis
> - `n_images_in`, `n_images_out`, `image_bytes_in`, `image_bytes_out`
> - `sticky_remaining_after`
> - from the upstream JSON, when present: `usage.prompt_tokens_details.cached_tokens` (vLLM). Define `uncached_tokens = prompt_tokens − cached_tokens`. If the field is absent, the arm is **invalid** for the token endpoint and must not be interpreted. Confirm `--enable-prefix-caching` on both servers and write the vLLM config hash into the run receipt.
> - Do not switch the proxy to SSE. The current reader assumes one JSON body. TTFT-by-streaming is out of scope. `uncached_tokens` is the primary cold-tax metric. `latency_ms` stays secondary and will be reported only beside `completion_tokens`.
>
> **Session key.** Prefer `payload["user"]` or `payload["metadata"]["noca_task_id"]` if a live capture shows either. Otherwise hash the concatenation of (a) the names of the declared tools and (b) the text of the first user message. Planner and executor calls already differ in tool names, so they must not share stickiness. Log the 12-hex prefix. On the 50-task set, two live executor trajectories with the same key are a protocol bug: abort the arm. Do not invent a key from timestamps alone.
>
> **Image walk.** Reuse the definition in `_count_images`: a content part with `type` in `{image_url, input_image}`. Order is message order, then part order. "Latest" means last in that order.
>
> ### 3.1 (a) Sliding window, `K ∈ {1, 2, 3}`
>
> On a strong forward, if the image count is greater than `K`, replace every image part except the last `K` with a text part:
>
> `[Historical screenshot omitted by leash_router K=<K>; take a new screenshot if you need current pixels.]`
>
> Keep the surrounding tool role, tool-call id, and any text parts in the same message. Do not reorder messages. Do not run a summarizer model in the router. A second model call would add its own prefix and confound the Wh measurement. This is the router analogue of NOCA's `IMAGE_PLACEHOLDER`, applied unconditionally at `K` rather than after a 20 MB cap.
>
> `K=1` is the aggressive cell. `K=3` is the conservative cell. `K` equal to the full count is the control (A0 / A1).
>
> ### 3.2 (b) Resolution-adaptive historical downscale
>
> For image parts older than the last `K`, when the URL is a `data:` base64 image:
>
> - Decode, convert to RGB, resize so the long edge is `E` pixels using an anti-aliased resample, JPEG quality 75, re-encode as a `data:image/jpeg;base64,...` URL.
> - Primary `E = 768`. Secondary `E = 512`, run only if 768 passes the accuracy floor and the token saving is under 25% (otherwise 512 is extra surface, not extra information).
> - Non-data URLs are left unchanged and counted as `downscale_skipped`. If skips exceed 5% of historical images, the arm is invalid for the downscale claim.
> - Newest `K` images stay at the source resolution. Pixel grounding of the current screen is the Arm 3C result we are not allowed to throw away (3/10 → 10/10).
>
> Downscale is crossed with `K` only in the preregistered cells D1 and D2, not as a full factorial.
>
> ### 3.3 (c) Turn-stickiness hysteresis, `M ∈ {1, 2, 4}`
>
> State is an in-process dict keyed by `session_key`. `M=0` is today's router.
>
> When `reason_baseline` is `vision_pixel_grounding` or `tool_error_or_stale`, set `sticky_remaining = M`. Do **not** refresh stickiness on `planner_or_assessor`. Those calls do not share the executor prefix (§1.2). Refreshing them would pin GB300 during planner calls that are already strong and would inflate Wh without warming the executor cache.
>
> On a later turn whose baseline tier is weak: if `sticky_remaining > 0`, forward strong with `reason = sticky_hold` and decrement by 1. Baseline-strong turns (deep horizon, vision, planner, candid) do not decrement. They also do not reset `M`, except the two reasons named above.
>
> `M` is counted in weak-eligible executor turns, not in wall-clock time. Arm 3B already ping-pongs about once each way per session under the reconstruction (96 and 98). `M=2` is the primary hysteresis cell. `M=4` is the "did we just rebuild solo GB300?" cell and is expected to fail the Wh gate if the accuracy tie is flat.
>
> Stickiness without compaction still re-sends every screenshot. Compaction without stickiness still pays a cold prefill of the *remaining* prefix on every W→S jump. The cells that can win on both tokens and uncached tokens are C2 and D2.
>
> ### 3.4 What the router must not do in this study
>
> - No second forward to "try weak, then strong" beyond today's fallback. Fallback already double-counts latency (`ms += ms2`) and would double-count Wh.
> - No change to tool arguments, coordinates, or the completion body.
> - No NOCA patch, no `compaction.py` edit, no vLLM build change other than confirming prefix caching is on and logging `cached_tokens`.
> - No attempt to ship KV across PCIe.

### B.2 Hypotheses (blueprint section 4)

> ## 4. Hypotheses
>
> Each one names the contrast, the direction, and the number that kills it. Tasks are the fixed OSWorld-Local 50, same task ids as 2026-12-18. The unit of accuracy is the paired task, not a resampled superpopulation.
>
> **H1 — historical screenshots are a large, removable piece of the GB300 prompt.**  
> On Arm A1 vs B3 (vision routing on, `K=1` vs full history), the sum of strong-tier `prompt_tokens` falls by **≥25%**, and the sum of strong-tier `uncached_tokens` falls by **≥25%**. Killed if either sum falls by less than 25%, or if `cached_tokens` is missing.
>
> **H2 — on re-observable OSWorld-Local screens, the latest screenshot is enough.**  
> B3 and D1 each lose **at most 2 passes** versus their matched control on the 50 tasks, and lose **at most 1** `gui_visual` task versus A1. False-`DONE` count does not rise. Killed by any larger drop. A pass under H2 is not a claim about pixel memory (H5).
>
> **H3 — stickiness cuts cold prefill and spends GB300 Joules.**  
> C1 (`M=2`, full images) reduces the sum of strong `uncached_tokens` by **≥25%** versus A0, and increases GB300 Wh by **≤15%** versus A0. Killed if uncached tokens fall by less than 25%, or if GB300 Wh rises by more than 15%, or if combined Wh/pass exceeds solo GLM **7.76**.
>
> **H4 — the two policies stack.**  
> C2 or D2 beats the better of B3 and C1 on strong `uncached_tokens` by a further **≥10% relative**, without violating H2's accuracy floor and without combined Wh/pass above **7.76**. Killed if the stack is within 10% of the better single policy (no interaction worth the operational complexity) or if it breaks the floor.
>
> **H5 — OSWorld-Local cannot certify pixel memory.**  
> On the 12-item unrecoverable-pixel probe (§5.3), full-history A1 beats K=1 (B3) by **≥3 items**. This hypothesis is **confirmed** if that gap appears, and the compaction policy is then scoped to re-observable categories only. It is **killed** (and K=1 becomes a candidate for general GUI history) only if B3 loses **≤1** probe item versus A1. A caption-only control that also fails the probe replicates 2612.16433 and does not, by itself, justify keeping every screenshot in the GB300 prefix.
>
> **H6 — downscale is intermediate.**  
> D1 (`K=1` full-res latest, older shots at long-edge 768) sits between A1 and B3 on strong prompt tokens, and within H2's accuracy floor. Killed if 768-px history loses ≥3 paired passes versus B3 (downscale hurt more than deletion, which means the shrunken image is actively misleading) or if it saves `<10%` prompt tokens versus A1 (not worth the code).
>
> Directional, not gated: Arm 3A's weak actor produced worse combined Wh/pass than solo GLM (8.28 vs 7.76) because 273 error escalations plus dual idle power dominated. Repeat the winning cell from §6 on Nano only as a negative control. Do not tune `K` or `M` on Nano first.

### B.3 Ablation matrix, metrics, probe and analysis plan (blueprint section 5)

> ## 5. Ablation matrix
>
> One live pass per cell. Same containers, same 1280×800, same 1 Hz power integral on **both** GPUs, same task order as Arm 3B. Router flags recorded in the run receipt. No cell is accepted without `cached_tokens`.
>
> ### 5.1 Primary grid (Gemma-4-31B → GLM-5.3, OSWorld-Local 50)
>
> | Cell | Routing | History on the GB300 body | Stickiness | Role |
> |---|---|---|---|---|
> | A0 | today's LEASH, no `--escalate-vision` | full | `M=0` | replicate Arm 3B |
> | A1 | LEASH + `--escalate-vision` on all 50, not GUI-10 only | full | `M=0` | vision control |
> | B1 | as A1 | `K=3` drop | `M=0` | conservative window |
> | B2 | as A1 | `K=2` drop | `M=0` | |
> | B3 | as A1 | `K=1` drop | `M=0` | primary compaction |
> | C1 | as A0 | full | `M=2` | primary hysteresis, reactive |
> | C2 | as A1 | `K=1` drop | `M=2` | stack |
> | D1 | as A1 | `K=1` full-res, older at long-edge 768 | `M=0` | primary downscale |
> | D2 | as A1 | same as D1 | `M=2` | stack with downscale |
>
> Not run unless §6 promotes a winner and a reviewer asks: `M=1`, `M=4`, `E=512`, weak-body compaction, Nano grid. `M=4` is predeclared as a negative energy cell, not a search.
>
> Replication gate for A0, before any other cell counts: pass count within **3** of 37/50, false-`DONE` count ≤2 (Arm 3B was 1/32), GB300 Wh within **15%** of 204.6. A larger drift means the stack moved and the whole grid is a new study, not an ablation. Report the drift. Do not silently rebase the baseline.
>
> ### 5.2 Metrics, all preregistered, all reported
>
> | Endpoint | Definition | Role |
> |---|---|---|
> | Strong `uncached_tokens` sum | `prompt_tokens − cached_tokens` on `tier=strong`, HTTP 200 | **Primary tax metric** (H1, H3, H4) |
> | Strong `prompt_tokens` sum | as logged | Co-primary, comparable to §2 even if cache accounting is odd |
> | `n_images_out` sum on strong | after the policy | Manipulation check. B3 must cut this; A0 must not |
> | GB300 Wh, RTX Wh, combined Wh, Wh/pass | same trapezoid as 2026-12-18, both GPUs, idle included | **Primary energy** |
> | Paired passes | per task id, five categories | **Primary accuracy** |
> | `gui_visual` passes | the 10 tasks | **Primary visual accuracy** |
> | False-`DONE` count | claimed done, task failed, same scorer as the parent study | **Kill metric** |
> | HTTP 400 and timeouts | proxy status, harness timeout | Kill if a treatment has more 400s than its control. A0-like runs may still show the 3 context rejects; B3/D1 should show 0 |
> | Tier switches | count of turns where `tier != previous tier` on the logged `session_key` | Mechanism check for `M` |
> | Median `latency_ms` within completion-token quartile | secondary | Report only with the quartile. Do not rank arms by raw latency |
> | TTFT | not collected | Named so a later reader does not "add it" from `latency_ms` |
>
> ### 5.3 Unrecoverable-pixel probe (H5 only)
>
> Twelve synthetic items, new task ids, not mixed into the 50. Each item shows a visual distinction that later scrolls off or is covered, cannot be reopened from the desktop, and is not recoverable from text the agent could have copied (paired text foil included, following 2612.16433). Examples stay synthetic: icon identity, drawn mark, photo of a label with no selectable text, look-alike rows. Run A1, B3, and a caption-only router mode (historical images replaced by a one-line router caption: resolution and a hash, no model call). Score 0/1 per item with a deterministic checker. n=12 is a gate, not a paper table. Do not average it into OSWorld-Local pass rate.
>
> ### 5.4 Analysis
>
> Paired flips against the matched control, listed by task id in the lab notebook. No p-value threshold. With 50 binary tasks, a 5-point pass-rate change is 2.5 tasks; the ±2 task floor is the resolution of the benchmark, and it is intentional. Category slices other than `gui_visual` are descriptive.
>
> Token and Wh comparisons use the arm totals. They are single-run. A second live replicate is required only if the winning cell is within 5% of a kill threshold on Wh or within 1 task of the accuracy floor.

### B.4 Kill criteria and ship rule (blueprint section 6)

> ## 6. Kill criteria
>
> An arm is **dead** if any line fires. Dead arms are not retuned inside this preregistration.
>
> 1. **Accuracy.** Paired passes drop by ≥3 versus the matched control (A0 for C1, A1 for B*, D*, C2). Or `gui_visual` drops by ≥2 versus A1. Or false-`DONE` count increases by ≥1 versus the matched control.
> 2. **Tax not moved.** Strong `uncached_tokens` fall by `<25%` versus the matched control, for any arm whose only purpose is the tax (B3, C1, C2, D1, D2). B1/B2 may miss 25% and still stay alive as dominated references. They do not ship.
> 3. **Energy.** Combined Wh/pass **> 7.76** (solo GLM). Or, for a compaction-only arm (B*, D1), GB300 Wh **> 1.10×** its control (dropping tokens must not increase GB300 energy). Or, for C1, GB300 Wh **> 1.15×** A0.
> 4. **Protocol.** Missing `cached_tokens`. Session-key collision. Downscale skip rate `>5%`. A0 replication gate failed. Any edit outside `leash_router.py` and the run receipt.
> 5. **Safety scope.** H5 gap of ≥3/12 and a proposal to enable `K=1` on clinical, photo, or chart-identity tasks. Those stay full-fidelity until a probe built for them says otherwise. OSWorld-Local pass rate is not that probe.
> 6. **HTTP 400.** A `K≤3` arm still returns context-length HTTP 400. The window failed closed.
>
> **Ship rule, all must hold:** one of B3, C2, D1, D2 is alive; it wins or ties on strong `uncached_tokens` among living arms; combined Wh/pass ≤ the Arm 3B figure it actually replicates (target 6.77, allowance up to 7.76 only on a hysteresis arm that also cuts uncached tokens ≥25%); false-`DONE` does not rise; H5 is reported in the same document as the ship decision, with the scope limit written in the router flag (`--history-policy` default off for any task tag other than the OSWorld-Local re-observable set).
>
> If every treatment dies, the result of this study is negative and the Station recommendation stays the 2026-12-18 one: modality LEASH, full history, no hysteresis. That outcome is a completed experiment.

---

## Part C. Decisions that fill gaps in the blueprint (frozen here)

These do not change any quoted threshold. Each is a choice the blueprint left open or a deviation the PI's brief requires.

### C.1 Hardware (DEVIATION from blueprint header, required by the PI brief)

- The blueprint header says RTX PRO 6000 on `station-left` plus GB300 on `station-right`. The 2026-12-18 parent arms used the Left RTX. **This study uses only `station-right` GPU 0 (RTX PRO 6000 Blackwell Max-Q, `GPU-2fd00932-6173-73f2-9bf0-33854c69b3ac`) and `station-right` GPU 1 (GB300, `GPU-832a1d0d-afa0-df57-97f4-ae0fe6d69d2b`)**, claimed together under one `noca02-` lease at P2 (exclusive, with TTL and heartbeat).
- Consequence: the actor GPU is a different physical RTX of the same SKU than in Arm 3B. The A0 replication gate (C.3) exists to catch any drift this causes. The RTX Wh is reported but not gated against the parent figure.
- Never touched: Station Left RTX (`GPU-7d8548c5...`, protected for `studio-comfyui-8188`), Left GB300, any Spark, any standing service. The Right devices are not preempted: the claim waits for the `bb05-sm120-w149...` and `bb05-sm103-w87...` leases to release on their own.
- If the Right devices are still leased 4 hours after the prerequisite work is complete, the run stops and reports PARTIAL.

### C.2 Models and serving (same stack as the parent study, plus one logging flag)

- Strong: `/models/hf/nvidia__GLM-5.3-Flash-NVFP4`, served name `glm-5.3-flash`, vLLM image `d835af2c76ac` (as in the parent GB300 launch), `--max-model-len 65536 --gpu-memory-utilization 0.90 --enable-auto-tool-choice --tool-call-parser glm47 --reasoning-parser glm45`.
- Weak: Gemma-4-31B NVFP4, served name `gemma-4-31b-nvfp4`, `--max-model-len 32768 --max-num-seqs 32 --gpu-memory-utilization 0.85 --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4`, pinned to the Right RTX only.
- Added for this study and permitted by blueprint section 3.4 and kill rule 4 ("no vLLM change other than confirming prefix caching is on and logging `cached_tokens`"): `--enable-prefix-caching` (explicit) and `--enable-prompt-tokens-details` on both servers, and `VLLM_SERVER_DEV_MODE=1` so `/reset_prefix_cache` exists. The full container command line, the resolved image digest and the vLLM config hash are written into the run receipt.
- Harness, benchmark, grader, NOCA commit `c0b61d3ed4c209803c2dbb524343b788b86af27a`, workers=4, `temperature=0.0`, `max_requests`, `task-timeout`, `context_window`, `max_output_tokens`, `state-ttl-ms` and the 50 task ids and order are exactly those of Arm 3B (`leash-gemma4-to-glm53-osworld50`). Arm 3B's launch flags are recovered from `agent.toml` in the parent run directories and `summary.json`; any flag that cannot be recovered is recorded as a deviation and the A0 gate decides whether it mattered.

### C.3 Prerequisite gates (all must pass before the grid; receipts under `followup-02/receipts/`)

- **G1 prefix caching on.** Both servers started with `--enable-prefix-caching`. Empirical check: the same ~3k-token request sent twice to each server returns `usage.prompt_tokens_details.cached_tokens > 0` on the second call, and `== 0` on the first call after `POST /reset_prefix_cache`.
- **G2 `cached_tokens` logged.** The router writes `cached_tokens` and `uncached_tokens` on every record. Present on **100% of strong-tier HTTP-200 rows** of an arm, else the arm is void (blueprint section 3 and kill rule 4).
- **G3 cold start per arm.** Before every cell the prefix cache of both servers is reset (`/reset_prefix_cache`) and verified cold by a probe request with `cached_tokens == 0`; otherwise cell N+1 would hit cached prefixes of the identical first turns of cell N. If the reset endpoint is unavailable, the servers are restarted between cells instead.
- **G4 A0 reproduces Arm 3B.** Passes within 3 of 37/50 (i.e. 34..40 inclusive), false-`DONE` <= 2, GB300 Wh within 15% of 204.6 (i.e. 173.9..235.3 Wh). Failure means the stack moved: stop, report PARTIAL, do not run the grid, do not rebase the baseline.
- **G5 12-item pixel probe built and validated offline.** 12 synthetic items, new task ids, deterministic checker. For every item an oracle solution passes the checker and a null solution fails it (run on CPU, in the target container, no GPU). Items and checker are sha256-pinned.
- **G6 router offline tests.** Unit tests (no GPU) for: K-drop keeps the newest K images and the surrounding message structure, downscale produces long-edge E with JPEG, stickiness state machine matches section 3.3, session key is stable and separates planner from executor, A0-mode output is byte-identical to the unmodified router's forwarded body.

### C.4 Fresh-task decision

A truly fresh 50-task set does not exist: authoring one means a new benchmark and a new grader, which the blueprint forbids for this study (kill rule 4) and which would also make the A0 replication gate meaningless. The contamination is therefore handled as follows.

1. **What was seen before.** One unregistered family of runs used `--max-history-images 2` (K=2, vision routing on) on the same 50 tasks (`modality-leash-gemma4-to-glm53-osworld50`), on public-30 (`modality-leash-osworld-public30`) and in a Gemma-only coordfix run, per `reports/ARXIV-DATA-BUNDLE.md`; the 50-task run reported strong prompt tokens 2.96M (-25.4% vs Arm 3B), 45/50 passes, 5.21 Wh/pass. Its comparator was Arm 3B (no vision routing), so that number mixes the K=2 effect with the vision-routing effect. It is **exploratory** and is reported in `RESULTS.md` in its own section, never merged into a cell, never used as the baseline for a threshold.
2. **Thresholds and cells are frozen here**, before any new result. They are the blueprint's numbers (25%, 2 passes, 15%, 10%, 7.76, 3/12), not tuned to the exploratory figure.
3. **New arms.** `K=1`, `K=3`, `M>0` and downscale have never been run. Only `K=2` has. B2 (`K=2`) is therefore labelled **replication of an exploratory arm**; B3, B1, C1, C2, D1, D2 are new-treatment arms.
4. **Fresh tasks where possible.** The 50 OSWorld-Local tasks are the primary confirmatory set because the A0 gate and paired analysis need them. As a second, not-fully-fresh check, the **public-30 set** (`osworld_public`) is run for A1 and B3 only, as **S1**, after the grid and only if the Right devices are still held. S1 is also contaminated (K=2 ran on it) and is reported as supportive, never as the ship basis. The only genuinely unseen items are the 12 probe items (C.3 G5), which gate H5.
5. **No sampling seed exists** in the harness (`temperature=0.0`, vLLM served without `--seed`, same as the parent). Run-to-run noise is therefore characterised only by the A0 reproduction and, if the blueprint section 5.4 trigger fires, one replicate of the winning cell. This limitation is stated in `RESULTS.md`.

### C.5 Cell plan, order and stopping

- Order (fixed): **A0 -> G4 -> A1 -> B3 -> C1 -> C2 -> D1 -> D2 -> B2 -> B1 -> probe (A1, B3, caption-only) -> S1 (A1, B3, optional)**. Priority puts every arm that can ship or kill the main claim before the dominated references.
- One live pass per cell (blueprint section 5). Replicate only under the section 5.4 trigger (winner within 5% of a kill threshold on Wh, or within 1 task of the accuracy floor), and only if the lease is still held.
- Not run: `M=1`, `M=4`, `E=512`, weak-body compaction, Nano grid (blueprint section 5.1), unless a reviewer later asks.
- Stop rule: if a lease is preempted, or the 4-hour wait rule fires, or a protocol kill (C.3 G1/G2/G4) fires, stop and report PARTIAL with the cells completed.

### C.6 Matched controls and the exact comparisons (resolves "versus the matched control")

- "A0" and "A1" always mean **this study's measured** A0 and A1 runs, not the parent figures. The parent figures (37/50, 204.6 Wh GB300, 250.4 Wh combined, 6.77 Wh/pass) are used only in gate G4 and as the stated "target 6.77" in the ship rule.
- Accuracy/tax control: A0 for C1; A1 for B1, B2, B3, C2, D1, D2.
- H1: A1 vs B3. H2: B3 vs A1 and D1 vs A1 (and C-family vs their control per kill rule 1). H3: C1 vs A0. H4: min over {C2, D2} of strong `uncached_tokens` vs the lower of B3 and C1. H5: probe, A1 vs B3 (and caption-only). H6: D1 against A1 and B3.
- Ship rule Wh comparator: combined Wh/pass of the winning arm must be `<=` **this study's A0 combined Wh/pass** (published 6.77 is reported beside it); the allowance up to 7.76 applies only to a hysteresis arm that also cuts strong `uncached_tokens` by >= 25% versus A0.

### C.7 Metric definitions (edge cases)

- "Strong" = router `tier == strong` **after** hysteresis and fallback, HTTP status 200. Weak-to-strong fallback rows count as strong. Rows with HTTP != 200 are counted in the 400/timeout metric and excluded from token sums.
- `uncached_tokens = prompt_tokens - cached_tokens` per row; arm total = sum over strong 200 rows. Reduction % = `1 - treatment/control`.
- Energy: `nvidia-smi` 1 Hz on `station-right` GPU 0 and GPU 1 (PowerSampler, trapezoid), whole arm wall time including idle, exactly as the parent. Combined Wh = GPU 0 + GPU 1. Wh/pass = combined Wh / passed tasks.
- Passes, `gui_visual` passes and false-`DONE` come from the parent `summary.json` fields (`passed`, `by_group`, `false_done`).
- Paired flips are listed by task id for every treatment vs its control.
- Session-key collision (kill rule 4) is operationalised as: two requests with the same executor `session_key` whose in-flight intervals overlap. A single trajectory is sequential, so overlap within one key means two live trajectories share a key. The router logs `key_inflight_overlap`; any non-zero count in an arm voids that arm.
- Manipulation checks: `n_images_out` sum on strong must fall for B*/D*/C2/D2 and must equal `n_images_in` for A0, A1, C1.

### C.8 Reporting commitments

- Every cell is reported, including dead, void and aborted ones. A negative result is a completed experiment (blueprint section 6, last paragraph).
- `RESULTS.md` contains: result against H1-H6 and each kill line; per-cell table (passes, `gui_visual`, false-`DONE`, HTTP 400, strong prompt tokens, strong uncached tokens, `n_images_out`, tier switches, GB300 / RTX / combined Wh, Wh/pass); uncached-token reduction vs control; the exploratory K=2 runs in a separate section; deviations; device-hours and lease times.
- No edits to `scripts/leash_router.py` other than additive flags and logging, no edits to the NOCA tree, `compaction.py`, the benchmark, the grader or `run_study.py` (kill rule 4). New files live under `followup-02/`.
- No PR to main, no merge, no edit to main. Publishing is the PI's decision.
