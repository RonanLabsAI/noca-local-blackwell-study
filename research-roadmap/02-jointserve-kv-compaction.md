# Novel Topic 2 — Cross-GPU Prefix Re-Prefill Tax and Vision-Token History Compaction

**Program:** RonanLabs NVIDIA NOCA v0.0.1 Blackwell study  
**Hardware target:** one DGX Station, GPU 0 RTX PRO 6000 Blackwell 96 GB (`station-left`) + GPU 1 GB300 256 GB HBM3e (`station-right`)  
**Status:** preregistration blueprint. No intervention has been run.  
**Date:** 2026-12-19 (PT). Parent measurements are from the 2026-12-18 study.  
**Pinned NOCA:** `c0b61d3ed4c209803c2dbb524343b788b86af27a` (unchanged). Interventions below touch only `scripts/leash_router.py`.  
**Traces used:**

- `runs/leash-gemma4-to-glm53-osworld50/router_trace.jsonl` (687 rows; Arm 3B)
- `runs/leash-nano30b-to-glm53-osworld50/router_trace.jsonl` (768 rows; Arm 3A)
- `runs/modality-leash-gemma4-to-glm53-gui10/router_trace.jsonl` (133 rows; Arm 3C, confirmatory scaling only)

**Cortex:** TCP `127.0.0.1:5433` was accepting connections. This process had no `psql` client and no confirmed Python driver, so no Cortex rows were read. Prior art below is from the papers, checked against the local NOCA tree. Nexus (RonanLabs, hybrid) returned no NOCA or JointServe decision; the feeder was stale.

---

## 0. Decision this blueprint is allowed to change

Ship or kill three router-only policies on the existing LEASH proxy, before any NOCA core patch and before any cross-model KV translation attempt:

1. Sliding-window screenshot drop, `K ∈ {1, 2, 3}`, applied only to the outbound GB300 body.
2. Long-edge downscale of historical screenshots, full resolution kept for the newest `K`.
3. Turn-stickiness hysteresis, `M ∈ {1, 2, 4}`, so a visual or error escalation stays on GB300 for `M` turns the baseline router would have sent back to the RTX.

Success is a paired improvement on uncached GB300 prompt tokens or on Joules, with a hard accuracy floor. Section 6 is the only decision rule.

---

## 1. Why this Station is a different problem from JointServe

### 1.1 What the 2026-12-18 router actually does

`leash_router.py` is a stateless OpenAI-compatible proxy. `decide_route` picks `weak` or `strong`. `_forward` copies the payload, overwrites `model`, and POSTs the full `messages` list. It does not drop images, resize pixels, or remember the previous tier. The log line stores `tier`, `reason`, `latency_ms` (time to full JSON body), `n_images`, `prompt_tokens`, and `completion_tokens`. It does not store a session id, TTFT, or `cached_tokens`.

Escalation reasons in Arm 3B (Gemma-4-31B on the RTX → GLM-5.3-Flash on GB300): `default_weak_actor` 277, `tool_error_or_stale` 199, `planner_or_assessor` 125, `deep_horizon_turn` 76, `fallback_default_weak_actor_http` 8, `candid_action_loop` 2. Arm 3C adds `vision_pixel_grounding` (73 of 133 turns) because wrong pixel clicks return HTTP 200 and never trip the error rule.

Both models stay loaded. The RTX actor is about 296 W mean when it runs the task alone. Solo GLM-5.3 on GB300 is 833 W mean, 349.14 Wh across the 50-task set, 7.76 Wh/pass at 45/50. Arm 3B cut GB300 energy to 204.6 Wh (−41.4%) and combined dual-GPU energy to 250.4 Wh (6.77 Wh/pass) at 37/50. That saving is the budget hysteresis is allowed to spend.

### 1.2 The heterogeneous prefix, stated exactly

A trajectory is one NOCA conversation. The proxy may send turn `t` to Gemma (or Nano-Omni) and turn `t+1` to GLM. Those two processes do not share a KV cache, for four independent reasons:

1. **Different weights.** Gemma-4-31B-IT-NVFP4 and Nemotron-3-Nano-Omni-30B are not GLM-5.3-Flash-NVFP4 (321B MoE). A KV block is the residual stream of a specific layer stack. Replaying Gemma's K and V into GLM is not a memory move. It is the wrong function.
2. **Different tokenizers and different vision towers.** The same 1280×800 screenshot becomes a different token span on each endpoint. The OLS slopes in Section 2 differ by model (about 3.2k prompt tokens per extra image on Gemma-weak, about 2.3k on GLM in Arm 3C, about 2.7k on GLM in Arm 3A). A shared tokenizer would still not share KV. Nexus already records that point for the unrelated MoM design (2026-10-29). It applies with more force here.
3. **Two resident address spaces, not one swap.** GPU 0 is 96 GB and holds the actor. GPU 1 is 256 GB and holds GLM. The Station does not need to evict GLM to run Gemma. JointServe's crash regime (every whole-model swap fails to finish) is not this machine's failure mode. The failure mode is a compulsory prefill of a foreign prefix on every tier change, while the other GPU's KV sits unused.
4. **Prefix caching is endpoint-local.** vLLM radix / automatic prefix caching hits only when the same engine sees a byte-identical token prefix. LEASH changes `model` and the destination engine has never seen those tokens. A later return to GB300 misses unless the GB300 blocks survived eviction and the messages are unchanged. Planner turns do not warm the executor cache: `decide_route` treats planner/assessor as a different tool surface (`response_format` or a short `final_result`/`plan`/`assess` tool list, usually `n_images = 0`, prompt tokens near 1.6k). That prefix is not the executor prefix.

NOCA's own compactor does not close this gap. `ExecutorCompaction` summarizes or calls `without_old_images` only after an estimated token threshold or after raw media exceeds `MAX_IMAGE_BYTES = 20_000_000`. `without_old_images` keeps screenshots from the latest `ModelResponse` onward and replaces older `BinaryContent` images with a fixed placeholder. `as_plain_conversation` keeps images for the summarizer. The image token estimate is a flat `4096 * 3` bytes, not the measured 2.3k–4.1k prompt tokens. OSWorld-Local screenshots are 1280×800. Trajectories still arrived at the router with 10, 21, and 23 images, so the 20 MB cap did not bind. Three Arm 3B requests then died in the proxy with HTTP 400, `prompt_tokens = null`, latency 92.3 / 158.5 / 170.4 ms, all `deep_horizon_turn`. The router is upstream of any NOCA summary and currently forwards the uncut list.

### 1.3 Prior art, and the cut against it

| Work | What it reuses | Why it does not price this Station |
|---|---|---|
| **JointServe, arXiv 2610.19822** | On one memory-constrained GPU, weight shards and KV blocks share a budget. Intent prefetch, partial `k*` residency, host-backed KV restoration so a **same-model** session survives a weight swap. OSWorld replay: session time −up to 49%, SLO attainment from 2.8–24.5% to 76.8–100%. | Restoration returns the same model's KV after a swap. Gemma KV is not GLM KV. This Station runs both models at once. There is no swap to hide, and host memory cannot translate a prefix across tokenizers. |
| **SwiftCache, arXiv 2606.16135** | A low-KV model donates idle GPU memory so a high-KV **same-architecture** model can store prefix blocks over NVLink. | Cross-GPU memory donation for one model's prefix. Not a cross-model, cross-tokenizer handoff. RTX and GB300 here run different VLMs. |
| **PrefillShare, arXiv 2602.12029** | Freeze a shared prefill module, fine-tune decode modules, hand off one KV for the same prompt. Reports up to 4.5× lower p95 latency. | Requires a training split we will not do on NVFP4 Gemma and GLM. Off the table for this program. |
| **HeteroServe, arXiv 2603.12707** | Split **one** VLM at the modality boundary: vision encoder vs decoder across consumer and datacenter GPUs. | We route whole requests between two full VLMs. The bytes that move are the OpenAI message list, not encoder activations of a single model. |
| **VLCache, arXiv 2512.12977; VisMemo, arXiv 2610.25136** | Reuse encoder and KV for the **same image** (exact or approximate) inside one model family. | Useful later as an intra-GB300 cache once a screenshot repeats. They do not make Gemma's cache readable by GLM. Not in the first ablation. |
| **ShelfKV, arXiv 2611.23769; HAE, arXiv 2602.02197; VisCache (EMNLP 2026); CAR-KV, arXiv 2612.01105** | Evict or shelf visual KV **inside one decode** so text does not crowd pixels, or ship a sparse visual KV to an edge decoder. | Intra-model attention policy or same-model disaggregation. LEASH never sees the KV tensor. The router can only edit the message list. |
| **Screenshot or Text Memory, arXiv 2612.16433** | Audits 5,152 tasks / 14 GUI benchmarks. Almost every visual item can be reopened, so scores cannot say when pixels beat text. On unrecoverable dense screens, screenshots beat even frontier captions by about 20 points. AndroTMem gains for DualMem were trajectory context, not the annotated pixels. | This is the accuracy threat for `K`. OSWorld-Local is mostly re-observable (the agent can call `screenshot` again). A pass-rate tie under `K=1` does **not** show that historical pixels were useless. Section 5 requires a separate unrecoverable-pixel probe. |

**Claim we will test, not assume:** on this Station the cross-GPU tax is the uncached prefill GLM performs on a prefix Gemma already paid for, and a large, separable piece of that prefix is historical screenshots the current click does not need. JointServe is the right citation for "agent switches should not throw away session state," and the wrong system for "two resident VLMs with incompatible KV."

---

## 2. What the logs already measure

All figures below are computed from the JSONL rows. `latency_ms` is end-to-end time until the proxy finished reading the body, not TTFT. Three Arm 3B rows are HTTP 400 with null usage and are omitted from token sums.

### 2.1 Marginals (exact)

| Arm | Rows (200) | Weak / strong | Prompt tokens, sum | Prompt mean / median / p90 / max | Images, count of rows with `n≥1` | Strong rows with `n≥1` | Prompt tokens on those strong rows |
|---|---:|---:|---:|---|---:|---:|---:|
| 3B Gemma→GLM | 684 of 687 | 277 / 410 | 5,752,995 | 8,411 / 4,096 / 22,710 / 65,046 | 203 | 105 | **2,778,338** (mean 26,460; mean 4.48 images) |
| 3A Nano→GLM | 768 of 768 | 233 / 535 | 7,185,813 | 9,357 / 5,603 / 20,941 / 65,138 | 259 | 190 | **3,733,771** (mean 19,651; mean 5.13 images) |
| 3C modality, GUI-10 | 133 of 133 | 18 / 115 | 1,552,366 | 11,672 / 9,815 / — / — | 82 | 81 | **1,346,371** (mean images 4.70) |

Text-only strong turns are a different object from image-bearing ones. Arm 3B: 302 strong rows with `n_images = 0` sum to 1,164,923 prompt tokens (mean 3,857). The 105 image-bearing strong rows are 70.4% of successful strong prompt tokens (2,778,338 / 3,943,261) from 25.8% of successful strong requests.

Arm 3B image histogram (all tiers): 0×481, 1×95, 2×19, 3×26, then a long tail to 23. Arm 3A tail reaches 21. Arm 3C (`--escalate-vision`) puts almost every screenshot on GB300 (weak image-bearing rows: 1).

### 2.2 Prompt tokens scale with `n_images`. End-to-end latency does not.

OLS, HTTP 200 only. `R²` is in-sample on this fixed log, not a forecast interval.

**Prompt tokens on `n_images`:**

| Slice | Fit | `R²` | `n` |
|---|---|---:|---:|
| 3B all | `4218 + 3945 · n_images` | 0.724 | 684 |
| 3B weak (Gemma) | `3521 + 3247 · n_images` | 0.734 | 277 |
| 3B strong (GLM) | `4927 + 4123 · n_images` | 0.735 | 407 |
| 3A strong (GLM) | `5113 + 2741 · n_images` | 0.914 | 535 |
| 3C strong (GLM, GUI) | `5321 + 2289 · n_images` | 0.897 | 115 |

Median curve, Arm 3A strong, buckets with `n≥4` (the cleanest line in the logs): `6306 + 2491 · n_images`, `R² = 0.992`. Medians: n=0 → 4,413; n=1 → 7,911; n=5 → 19,955; n=10 is between n=9 (28,492) and n=11 (33,576); n=19 → 52,402.

Median curve, Arm 3C strong: n=0 → 3,510; n=1 → 8,829 (**+5,319 for the first screenshot**); n=2 → 9,977; n=4 → 14,871; n=8 → 23,497; n=10 → 26,200. From n=1 to n=10 the median rises 1,930 tokens per extra image. That step mixes new tool text with new pixels. It is an **upper bound** on the tokens a dropped historical screenshot would remove, not a pure vision-token count. The first screenshot is more expensive than the later ones, so a K=1 policy that keeps the latest image does not capture the +5,319 jump. It aims at the later slope.

Gemma-weak medians (RTX), which stay monotonic: n=0 → 2,866; n=1 → 4,575; n=5 → 24,354; n=8 → 27,343; n=11 → 31,438. A median-to-median OLS on buckets with at least two rows is about `7894 + 2572 · n_images` (`R² = 0.82`) and is pulled up by the jump at n=2–3. Do not quote a single tokens-per-image constant across models.

**Latency, controlling for decode length.** This is the result that blocks a naive "images are slow" claim:

| Slice | `latency_ms` | `R²` |
|---|---|---:|
| 3B strong | `189 + 0.0058 · prompt_tokens + 8.37 · completion_tokens` | 0.991 |
| 3B weak | `−138 + 0.085 · prompt_tokens + 27.62 · completion_tokens` | 0.875 |
| 3A strong | `961 − 0.0039 · prompt_tokens + 7.85 · completion_tokens` | 0.730 |
| 3A weak | `133 + 0.0005 · prompt_tokens + 10.03 · completion_tokens` | 0.997 |
| 3C strong | `972 − 0.038 · prompt_tokens + 8.14 · completion_tokens` | 0.968 |

On GB300 in Arm 3B, an extra prompt token adds about **0.006 ms** to the full response, and an extra completion token adds **8.4 ms**. High-image strong turns look *fast* in the raw means because they decode less, not because prefill is free. Arm 3B strong, mean completion tokens: 922 at 0 images, 845 at 1–2, 525 at 3–8, **211 at 9+** (median 116). The three HTTP 400s at 10, 21, and 23 images (92–170 ms) sit in that tail and must not be read as cache hits.

Univariate `latency ~ n_images` on the strong tier is negative (3B slope −405 ms/image, r = −0.16; 3A slope −250). That sign is confounding. It is not evidence against a prefill tax.

Weak-tier Gemma is the only slice where prefill is visible in end-to-end time: about 0.085 ms per prompt token and 249 ms per extra image after controlling for completion tokens (`R² = 0.85`). At the RTX decode rate (28 ms/token) a 200-token tool call dominates a several-thousand-token prefix. **The cold-prefix tax is therefore not identifiable from `latency_ms` in these logs.** It is identifiable as tokens that cross a tier boundary, and it will be identifiable as `prompt_tokens − cached_tokens` once the proxy records vLLM's cached-token field.

### 2.3 Tier changes (reconstructed; secondary)

The log has no task id. Peak in-flight requests, treating each row as occupying `[ts − latency, ts]`, is 4 in both 50-task arms. Sessions below are a greedy reconstruction, not ground truth:

- A row joins an open session only if that session's last end is at or before this row's start (+0.15 s), prompt tokens strictly increase by at most 25,000, and the image count does not fall by more than 1.
- Otherwise it opens a session.
- Open sessions older than 180 s are dropped.

This yielded **42 sessions for Arm 3B** (true task count 50) and **55 for Arm 3A**. Mean turns 16.4 and 14.0. Treat switch counts as approximate. Per-request tables in §2.1 are the exact facts. The reconstruction is good enough to show ping-pong is common, and too dirty to support a Wh estimate.

Adjacent pairs inside reconstructed sessions:

| Arm | Weak→strong | Strong→weak | Strong stay | Weak stay | W→S prompt sum | W→S mean / median prompt | W→S mean images |
|---|---:|---:|---:|---:|---:|---|---:|
| 3B | 96 | 98 | 282 | 169 | 695,687 | 7,247 / 3,870 | 0.68 |
| 3A | 111 | 123 | 372 | 107 | 992,865 | 8,945 / 6,048 | 1.16 |
| 3C | 13 | 12 | 87 | 4 | 100,809 | 7,755 / 8,161 | 1.08 |

Arm 3B W→S reasons: `tool_error_or_stale` 62, `planner_or_assessor` 24, `deep_horizon_turn` 8, plus two rare tags. Most cold arrivals are **not** the long screenshot tails. The median cold prefix is 3,870 tokens. The expensive tails are the strong-stay image turns (deep horizon keeps the session on GB300 once `assistant` tool calls reach 8, so those prefixes can hit GB300's own radix cache). That split is why hysteresis and screenshot compaction are different treatments:

- **Compaction** attacks the 2.78M strong prompt tokens on image-bearing turns, whether the tier stayed or switched.
- **Hysteresis** attacks the ~96–111 weak→strong handoffs per 50 tasks, whose median prefix is a few thousand tokens and whose image count is often zero. It will not, by itself, shrink a 50k-token screenshot prefix that is already on GB300. It stops the next return to the RTX from forcing that prefix to be rebuilt.

Matched prompt-token bands do **not** show W→S slower than strong-stay in `latency_ms`. At 4k–8k tokens in Arm 3B, W→S median latency is 5,513 ms (n=29) and strong-stay is 4,780 ms (n=124), with median completion 670 vs 544. The gap is compatible with decode length. This blueprint does not claim a measured millisecond tax from the current logs.

### 2.4 Upper bound on tokens a K=1 drop could remove, and why it is an upper bound

If the Arm 3B strong slope (4,123 tokens per image) were entirely vision tokens, dropping `n−1` historical images on the 105 image-bearing strong turns (mean `n−1` = 3.48) would remove about **1.51M** prompt tokens, 38% of successful strong prompt tokens, 54% of image-bearing strong prompt tokens. The Arm 3C later-image slope (about 1.9k–2.3k) cuts that bound to roughly 0.7–0.8M on the same 105 turns.

The slope is contaminated by tool-result text that grows with turn depth. `K` does not delete that text. **Preregistered expectation, not a result:** K=1 on the strong outbound body reduces strong `prompt_tokens` by less than the 4,123·(n−K) upper bound and by more than zero. The experiment measures the actual delta. A paper that quotes 1.51M as a saving will be wrong.

### 2.5 What these logs cannot answer

- TTFT, prefill tok/s, and prefix-cache hit rate. `cached_tokens` was not stored.
- True session boundaries. Switch counts in §2.3 can merge or split tasks (42 and 55 vs 50).
- Joules attributable to a single prefill. GPU power is a 1 Hz `nvidia-smi` integral over the whole arm (Arm 3B: GB300 204.6 Wh, combined 250.4 Wh, 6.77 Wh/pass). Do not multiply token sums by 833 W.
- Whether historical pixels were necessary. Pass/fail is not in the router log. Accuracy stays a live paired rerun.
- Image pixel size. `n_images` counts `image_url` and `input_image` parts. Bytes are not logged, so a downscale effect cannot be back-cast.

---

## 3. Interventions inside `leash_router.py` only

All three edit the **outbound copy** after `decide_route` and before `_forward`. NOCA's stored history stays intact, so a later weak turn still receives the original list unless that arm also compacts the weak body. Primary arms compact **strong forwards only**. The RTX actor keeps full fidelity. That matches the tax: GB300 is the expensive prefill.

Shared instrumentation, added to every JSONL record, including the control arm (otherwise the control is not comparable):

- `session_key` (see below), `turn_index`
- `tier_baseline`, `reason_baseline` from today's `decide_route`, then `tier`, `reason` after hysteresis
- `n_images_in`, `n_images_out`, `image_bytes_in`, `image_bytes_out`
- `sticky_remaining_after`
- from the upstream JSON, when present: `usage.prompt_tokens_details.cached_tokens` (vLLM). Define `uncached_tokens = prompt_tokens − cached_tokens`. If the field is absent, the arm is **invalid** for the token endpoint and must not be interpreted. Confirm `--enable-prefix-caching` on both servers and write the vLLM config hash into the run receipt.
- Do not switch the proxy to SSE. The current reader assumes one JSON body. TTFT-by-streaming is out of scope. `uncached_tokens` is the primary cold-tax metric. `latency_ms` stays secondary and will be reported only beside `completion_tokens`.

**Session key.** Prefer `payload["user"]` or `payload["metadata"]["noca_task_id"]` if a live capture shows either. Otherwise hash the concatenation of (a) the names of the declared tools and (b) the text of the first user message. Planner and executor calls already differ in tool names, so they must not share stickiness. Log the 12-hex prefix. On the 50-task set, two live executor trajectories with the same key are a protocol bug: abort the arm. Do not invent a key from timestamps alone.

**Image walk.** Reuse the definition in `_count_images`: a content part with `type` in `{image_url, input_image}`. Order is message order, then part order. "Latest" means last in that order.

### 3.1 (a) Sliding window, `K ∈ {1, 2, 3}`

On a strong forward, if the image count is greater than `K`, replace every image part except the last `K` with a text part:

`[Historical screenshot omitted by leash_router K=<K>; take a new screenshot if you need current pixels.]`

Keep the surrounding tool role, tool-call id, and any text parts in the same message. Do not reorder messages. Do not run a summarizer model in the router. A second model call would add its own prefix and confound the Wh measurement. This is the router analogue of NOCA's `IMAGE_PLACEHOLDER`, applied unconditionally at `K` rather than after a 20 MB cap.

`K=1` is the aggressive cell. `K=3` is the conservative cell. `K` equal to the full count is the control (A0 / A1).

### 3.2 (b) Resolution-adaptive historical downscale

For image parts older than the last `K`, when the URL is a `data:` base64 image:

- Decode, convert to RGB, resize so the long edge is `E` pixels using an anti-aliased resample, JPEG quality 75, re-encode as a `data:image/jpeg;base64,...` URL.
- Primary `E = 768`. Secondary `E = 512`, run only if 768 passes the accuracy floor and the token saving is under 25% (otherwise 512 is extra surface, not extra information).
- Non-data URLs are left unchanged and counted as `downscale_skipped`. If skips exceed 5% of historical images, the arm is invalid for the downscale claim.
- Newest `K` images stay at the source resolution. Pixel grounding of the current screen is the Arm 3C result we are not allowed to throw away (3/10 → 10/10).

Downscale is crossed with `K` only in the preregistered cells D1 and D2, not as a full factorial.

### 3.3 (c) Turn-stickiness hysteresis, `M ∈ {1, 2, 4}`

State is an in-process dict keyed by `session_key`. `M=0` is today's router.

When `reason_baseline` is `vision_pixel_grounding` or `tool_error_or_stale`, set `sticky_remaining = M`. Do **not** refresh stickiness on `planner_or_assessor`. Those calls do not share the executor prefix (§1.2). Refreshing them would pin GB300 during planner calls that are already strong and would inflate Wh without warming the executor cache.

On a later turn whose baseline tier is weak: if `sticky_remaining > 0`, forward strong with `reason = sticky_hold` and decrement by 1. Baseline-strong turns (deep horizon, vision, planner, candid) do not decrement. They also do not reset `M`, except the two reasons named above.

`M` is counted in weak-eligible executor turns, not in wall-clock time. Arm 3B already ping-pongs about once each way per session under the reconstruction (96 and 98). `M=2` is the primary hysteresis cell. `M=4` is the "did we just rebuild solo GB300?" cell and is expected to fail the Wh gate if the accuracy tie is flat.

Stickiness without compaction still re-sends every screenshot. Compaction without stickiness still pays a cold prefill of the *remaining* prefix on every W→S jump. The cells that can win on both tokens and uncached tokens are C2 and D2.

### 3.4 What the router must not do in this study

- No second forward to "try weak, then strong" beyond today's fallback. Fallback already double-counts latency (`ms += ms2`) and would double-count Wh.
- No change to tool arguments, coordinates, or the completion body.
- No NOCA patch, no `compaction.py` edit, no vLLM build change other than confirming prefix caching is on and logging `cached_tokens`.
- No attempt to ship KV across PCIe.

---

## 4. Hypotheses

Each one names the contrast, the direction, and the number that kills it. Tasks are the fixed OSWorld-Local 50, same task ids as 2026-12-18. The unit of accuracy is the paired task, not a resampled superpopulation.

**H1 — historical screenshots are a large, removable piece of the GB300 prompt.**  
On Arm A1 vs B3 (vision routing on, `K=1` vs full history), the sum of strong-tier `prompt_tokens` falls by **≥25%**, and the sum of strong-tier `uncached_tokens` falls by **≥25%**. Killed if either sum falls by less than 25%, or if `cached_tokens` is missing.

**H2 — on re-observable OSWorld-Local screens, the latest screenshot is enough.**  
B3 and D1 each lose **at most 2 passes** versus their matched control on the 50 tasks, and lose **at most 1** `gui_visual` task versus A1. False-`DONE` count does not rise. Killed by any larger drop. A pass under H2 is not a claim about pixel memory (H5).

**H3 — stickiness cuts cold prefill and spends GB300 Joules.**  
C1 (`M=2`, full images) reduces the sum of strong `uncached_tokens` by **≥25%** versus A0, and increases GB300 Wh by **≤15%** versus A0. Killed if uncached tokens fall by less than 25%, or if GB300 Wh rises by more than 15%, or if combined Wh/pass exceeds solo GLM **7.76**.

**H4 — the two policies stack.**  
C2 or D2 beats the better of B3 and C1 on strong `uncached_tokens` by a further **≥10% relative**, without violating H2's accuracy floor and without combined Wh/pass above **7.76**. Killed if the stack is within 10% of the better single policy (no interaction worth the operational complexity) or if it breaks the floor.

**H5 — OSWorld-Local cannot certify pixel memory.**  
On the 12-item unrecoverable-pixel probe (§5.3), full-history A1 beats K=1 (B3) by **≥3 items**. This hypothesis is **confirmed** if that gap appears, and the compaction policy is then scoped to re-observable categories only. It is **killed** (and K=1 becomes a candidate for general GUI history) only if B3 loses **≤1** probe item versus A1. A caption-only control that also fails the probe replicates 2612.16433 and does not, by itself, justify keeping every screenshot in the GB300 prefix.

**H6 — downscale is intermediate.**  
D1 (`K=1` full-res latest, older shots at long-edge 768) sits between A1 and B3 on strong prompt tokens, and within H2's accuracy floor. Killed if 768-px history loses ≥3 paired passes versus B3 (downscale hurt more than deletion, which means the shrunken image is actively misleading) or if it saves `<10%` prompt tokens versus A1 (not worth the code).

Directional, not gated: Arm 3A's weak actor produced worse combined Wh/pass than solo GLM (8.28 vs 7.76) because 273 error escalations plus dual idle power dominated. Repeat the winning cell from §6 on Nano only as a negative control. Do not tune `K` or `M` on Nano first.

---

## 5. Ablation matrix

One live pass per cell. Same containers, same 1280×800, same 1 Hz power integral on **both** GPUs, same task order as Arm 3B. Router flags recorded in the run receipt. No cell is accepted without `cached_tokens`.

### 5.1 Primary grid (Gemma-4-31B → GLM-5.3, OSWorld-Local 50)

| Cell | Routing | History on the GB300 body | Stickiness | Role |
|---|---|---|---|---|
| A0 | today's LEASH, no `--escalate-vision` | full | `M=0` | replicate Arm 3B |
| A1 | LEASH + `--escalate-vision` on all 50, not GUI-10 only | full | `M=0` | vision control |
| B1 | as A1 | `K=3` drop | `M=0` | conservative window |
| B2 | as A1 | `K=2` drop | `M=0` | |
| B3 | as A1 | `K=1` drop | `M=0` | primary compaction |
| C1 | as A0 | full | `M=2` | primary hysteresis, reactive |
| C2 | as A1 | `K=1` drop | `M=2` | stack |
| D1 | as A1 | `K=1` full-res, older at long-edge 768 | `M=0` | primary downscale |
| D2 | as A1 | same as D1 | `M=2` | stack with downscale |

Not run unless §6 promotes a winner and a reviewer asks: `M=1`, `M=4`, `E=512`, weak-body compaction, Nano grid. `M=4` is predeclared as a negative energy cell, not a search.

Replication gate for A0, before any other cell counts: pass count within **3** of 37/50, false-`DONE` count ≤2 (Arm 3B was 1/32), GB300 Wh within **15%** of 204.6. A larger drift means the stack moved and the whole grid is a new study, not an ablation. Report the drift. Do not silently rebase the baseline.

### 5.2 Metrics, all preregistered, all reported

| Endpoint | Definition | Role |
|---|---|---|
| Strong `uncached_tokens` sum | `prompt_tokens − cached_tokens` on `tier=strong`, HTTP 200 | **Primary tax metric** (H1, H3, H4) |
| Strong `prompt_tokens` sum | as logged | Co-primary, comparable to §2 even if cache accounting is odd |
| `n_images_out` sum on strong | after the policy | Manipulation check. B3 must cut this; A0 must not |
| GB300 Wh, RTX Wh, combined Wh, Wh/pass | same trapezoid as 2026-12-18, both GPUs, idle included | **Primary energy** |
| Paired passes | per task id, five categories | **Primary accuracy** |
| `gui_visual` passes | the 10 tasks | **Primary visual accuracy** |
| False-`DONE` count | claimed done, task failed, same scorer as the parent study | **Kill metric** |
| HTTP 400 and timeouts | proxy status, harness timeout | Kill if a treatment has more 400s than its control. A0-like runs may still show the 3 context rejects; B3/D1 should show 0 |
| Tier switches | count of turns where `tier != previous tier` on the logged `session_key` | Mechanism check for `M` |
| Median `latency_ms` within completion-token quartile | secondary | Report only with the quartile. Do not rank arms by raw latency |
| TTFT | not collected | Named so a later reader does not "add it" from `latency_ms` |

### 5.3 Unrecoverable-pixel probe (H5 only)

Twelve synthetic items, new task ids, not mixed into the 50. Each item shows a visual distinction that later scrolls off or is covered, cannot be reopened from the desktop, and is not recoverable from text the agent could have copied (paired text foil included, following 2612.16433). Examples stay synthetic: icon identity, drawn mark, photo of a label with no selectable text, look-alike rows. Run A1, B3, and a caption-only router mode (historical images replaced by a one-line router caption: resolution and a hash, no model call). Score 0/1 per item with a deterministic checker. n=12 is a gate, not a paper table. Do not average it into OSWorld-Local pass rate.

### 5.4 Analysis

Paired flips against the matched control, listed by task id in the lab notebook. No p-value threshold. With 50 binary tasks, a 5-point pass-rate change is 2.5 tasks; the ±2 task floor is the resolution of the benchmark, and it is intentional. Category slices other than `gui_visual` are descriptive.

Token and Wh comparisons use the arm totals. They are single-run. A second live replicate is required only if the winning cell is within 5% of a kill threshold on Wh or within 1 task of the accuracy floor.

---

## 6. Kill criteria

An arm is **dead** if any line fires. Dead arms are not retuned inside this preregistration.

1. **Accuracy.** Paired passes drop by ≥3 versus the matched control (A0 for C1, A1 for B*, D*, C2). Or `gui_visual` drops by ≥2 versus A1. Or false-`DONE` count increases by ≥1 versus the matched control.
2. **Tax not moved.** Strong `uncached_tokens` fall by `<25%` versus the matched control, for any arm whose only purpose is the tax (B3, C1, C2, D1, D2). B1/B2 may miss 25% and still stay alive as dominated references. They do not ship.
3. **Energy.** Combined Wh/pass **> 7.76** (solo GLM). Or, for a compaction-only arm (B*, D1), GB300 Wh **> 1.10×** its control (dropping tokens must not increase GB300 energy). Or, for C1, GB300 Wh **> 1.15×** A0.
4. **Protocol.** Missing `cached_tokens`. Session-key collision. Downscale skip rate `>5%`. A0 replication gate failed. Any edit outside `leash_router.py` and the run receipt.
5. **Safety scope.** H5 gap of ≥3/12 and a proposal to enable `K=1` on clinical, photo, or chart-identity tasks. Those stay full-fidelity until a probe built for them says otherwise. OSWorld-Local pass rate is not that probe.
6. **HTTP 400.** A `K≤3` arm still returns context-length HTTP 400. The window failed closed.

**Ship rule, all must hold:** one of B3, C2, D1, D2 is alive; it wins or ties on strong `uncached_tokens` among living arms; combined Wh/pass ≤ the Arm 3B figure it actually replicates (target 6.77, allowance up to 7.76 only on a hysteresis arm that also cuts uncached tokens ≥25%); false-`DONE` does not rise; H5 is reported in the same document as the ship decision, with the scope limit written in the router flag (`--history-policy` default off for any task tag other than the OSWorld-Local re-observable set).

If every treatment dies, the result of this study is negative and the Station recommendation stays the 2026-12-18 one: modality LEASH, full history, no hysteresis. That outcome is a completed experiment.

---

## 7. Out of scope

- Implementing the policies, running the grid, and touching `noca_agent/compaction.py`.
- Cross-model KV translation, PrefillShare fine-tunes, JointServe weight swapping, SwiftCache donation, VLCache approximate image reuse.
- Streaming TTFT, vLLM source changes, and any Wh number computed by multiplying these logs by 833 W.
- Clinical SEAM-24. Compaction is not cleared for it by this design.
- Cortex write-back. The query was not executed.
