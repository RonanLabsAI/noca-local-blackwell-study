# Preregistration: Visual-Change-Verified Adaptive LEASH (`--visual-diff-verify`) + Hash-Based State Freshness

**Program:** RonanLabs NVIDIA NOCA v0.0.1 Blackwell study, novel topic 1  
**Status:** Preregistered blueprint. No pilot data exist for this arm.  
**Date locked:** 2026-12-19 (Pacific)  
**Pinned NOCA:** `c0b61d3ed4c209803c2dbb524343b788b86af27a` (`noca` CLI `v0.0.1`). Core stays unmodified.  
**Parent evidence:** [FINAL-REPORT.md](/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/reports/FINAL-REPORT.md), [leash_router.py](/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/scripts/leash_router.py)  
**Prior-art search (2026-12-19):** Nexus hybrid search on LEASH, CANDID, visual-state verification, pixel-diff, SSIM, and adaptive computer-use escalation returned the 2026-12-18 study and no earlier RonanLabs decision to route on post-click perceptual change. Cortex Postgres `127.0.0.1:5433` / database `cortex` did not answer (TCP timeout; `psql` is not installed). Paper claims below are taken from the arXiv abstracts and, where noted, from the HTML of those papers. Nexus feeder `tower-discord-ingest` was stale at search time.

Historical numbers cited below are frozen from the 2026-12-18 report. They are the baselines this preregistration predicts against. They are not outcomes of this arm.

---

## 1. Prior-art differentiation

| Source | What it actually decides | What this blueprint adds |
|---|---|---|
| LEASH, arXiv:2610.22280 (Wang et al., 2026-10-15) | Training-free weak-to-strong handoff from the weak model's **latent uncertainty** (task-level, step-level, then a shadow observer). Uncertainty reuses activations. Reported OSWorld gain is over random escalation at matched rate (Qwen3.5-35B-A3B at 73.66% vs always-on Opus 5 at 72.90%, −19.2% cost). | Our Dec 18 router is a **text-proxy** LEASH: planner/assessor, tool-error keywords, identical tool-call loops, turn depth. It never reads activations. This topic adds a **post-action perceptual predicate**. A click that returns HTTP 200 with no keyword "error" has low textual uncertainty and high pixel error. Latent uncertainty is not this signal. |
| CANDID, arXiv:2611.24977 (Lee & Choi, 2026-11-17) | At sparse failure points, sample alternate actions. Loop recovery matches **action type + target within τ pixels** (main setting r=3, τ=80, window 5). DONE requires unanimous candidate consensus. | A silent miss is often **one** wrong coordinate, then a different wrong coordinate. That does not trip identical-call detection (`candid_action_loop` in `decide_route`, window 2). CANDID never asks whether the screen changed. We escalate from a measured no-effect, and we do not sample candidates or gate DONE by vote. |
| ADM, arXiv:2612.11711 (Ma et al., 2026-12-07) | A student ranks candidate actions from preferences a teacher labeled with **privileged lookahead**. Qwen3.5-9B SFT + ADM reaches 60.1% on OSWorld-Verified. Requires training. | Training-free. The "lookahead" is the controller's own successor observation, already paid for by the action, used only to choose the **next model**, not to rank unexecuted candidates. |
| Screenshots Are Not State, arXiv:2611.39728 (Abrich; v3 abstract) | Off-screen commit risk (**Regime III**): lost or late writes that no screenshot shows. CommitJIT / AdaptiveCommitJIT: idempotency, settle-and-reconcile, duplicate bounds. v3: in Regime I (on-screen state), frontier models reading page text already avoid duplicates. v2's CommitJIT checks rare mutation boundaries with a write-ahead log and a calibrated visual verifier, because a per-step vision critic's false positives compound with horizon. | We stay in **Regime I on-screen click effect** for routing. We do not claim to detect a lost save, a duplicate order, or an off-screen tab. We do not put a VLM critic on every step. The check is a deterministic crop diff already implied by NOCA's successor payload. Abrich's warning is why the diff only **escalates the next grounding turn**. It never authorizes DONE. |
| NOCA v0.0.1 computer controller | `ActionResult.successor` already carries `VisualDiff` (`status`, `geometry_changed`, `changed_regions`, `change_metric`, `change_score`) and `SemanticDiff` ([outcomes.py](/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/noca-src/controllers/computer_controller/contracts/outcomes.py)). `computer_action`'s docstring says HTTP success is not proof ([interaction.py](/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/noca-src/agent/src/noca_agent/interaction.py) lines 128–131). `state_id` freshness is a clock plus resource epoch (`VISUAL_STATE_TTL_MS`, default 30s). | We do not invent visual diff. We **read the diff the controller already returns**, inside the OpenAI proxy, and turn a no-effect click into the escalation reason `visual_noop`. Separately, a masked perceptual hash says whether a new `state_id` is real screen drift. The Dec 18 TTL ablation is the warrant: 30s→120s left `gui_visual` at 3/10, still logged 77 stale-state errors from focus and geometry, and raised false-DONE from 4.2% to 40% (2/5). |

Adjacent work we will cite and not re-implement: Safety Gates for screenshot agents (arXiv:2612.14401) gates a click **before** it runs, with a learned encoder and a user hold. Srinivasan (arXiv:2610.39282) measures staleness **during page load**, before the click. Neither is a post-click router between two local GPUs.

**Novelty claim, one sentence.** On an unmodified NOCA v0.0.1, a training-free proxy keeps the RTX PRO 6000 actor for screenshot turns whose last mutating click produced a masked perceptual or semantic change, and sends only no-effect or geometry-drift turns to the GB300, while a clock-masked visual hash stops the router from treating TTL refresh or a ticking clock as either progress or staleness.

That claim is false if the controller's successor diff is stripped from the chat transcript and the proxy cannot see two screenshots, or if no-effect clicks are rare in the 3/10 failures. Both are measured in the pilot before any accuracy claim.

---

## 2. Problem statement

### 2.1 Reactive error routing misses HTTP 200 silent clicks

Arm LEASH-3B (`Gemma-4-31B` on RTX PRO 6000 → `GLM-5.3-Flash` on GB300) scored **3/10** on `gui_visual`. Solo Gemma-4 was also **3/10**. Solo GLM-5.3 was **10/10**. The router escalates when the latest tool message contains `stale`, `validation`, `error`, `invalid`, `failed`, `retry`, `exception`, `rejected`, or `not found` (`decide_route` in `leash_router.py`).

A wrong pixel click is a successful controller transaction. NOCA returns HTTP 200. The tool text has none of those keywords. `state_id` advances to `final_successor_state_id`. The weak model plans the next click from a screen that did not do what it intended. CANDID's identical-call check also stays quiet if the coordinates move. The modality that failed is the one the error channel cannot see. That is why 3B's non-GUI score can be 34/40 while GUI stays at 3/10.

### 2.2 Unconditional `--escalate-vision` spends the GB300 on turns the sidecar can ground

Arm 3C set `--escalate-vision`: any request with an image and a tool name containing `computer` goes to the strong tier (`vision_pixel_grounding`). On the same 10 GUI tasks: **10/10**, **0/8 false-DONE**, **5.90 Wh/pass**, weak turns **13.5% (18/133)** at 0.88s vs strong 6.20s. The GB300 did almost every screenshot grounding turn. The RTX PRO 6000's 2.10s non-GUI advantage (Arm 3B, **40.3%** of turns, 277/687) never gets to apply inside GUI tasks. The Station's second GPU is parked for the modality where the failure is intermittent, not universal. Gemma's GUI miss rate on this set is 7/10 tasks, not 10/10 clicks. Many clicks inside a passing GLM trajectory, and some clicks inside a failing Gemma trajectory, do change the intended control.

### 2.3 Clock TTL is the wrong freshness bit

`VISUAL_STATE_TTL_MS=120000` on Nemotron-3.5-Super-VL GUI-10: pass **3/10** (unchanged), **77** `stale_state_errors`, **14.55 Wh/pass**, false-DONE **2/5 (40%)**. The report attributes the stale errors to focus and geometry, not to the clock. A longer lease lets the model cite an old screenshot as evidence. NOCA's completion gate checks evidence **eligibility**, not relevance, so a longer-lived `state_id` raises false-DONE.

Two different facts get one identifier today:

1. **Lease:** this `state_id` is young enough that the controller will accept a click.
2. **Identity:** the pixels the model aimed at are still the pixels on screen.

A visual hash splits them. Let `H(I)` be a 64-bit difference hash of screenshot `I` after masking the clock rectangle, the cursor box, and a 1-pixel high-frequency residual. `state_id` may change because the controller captured a successor or because the lease rolled. If the Hamming distance `d(H(I_t), H(I_{t-1})) ≤ δ_same`, the screen did not drift. If `d > δ_drift` outside the mask, coordinates from `I_{t-1}` are stale even when the clock lease is still valid. Routing and "did the click work?" read `H`. The controller lease stays at 30s. We do not lengthen TTL.

### 2.4 Formal predicate

For a mutating visual action `a` (click, drag, scroll, type, hotkey) aimed at point or region `p`, with pre-image `I⁻` (the screenshot bound to `a.state_id`) and post-image `I⁺` (successor screenshot or the next observation):

- `crop(I, p, r)` is the axis-aligned square of radius `r` pixels around `p`, clipped to the capture.
- `L1(A,B) = mean |A−B|` over unmasked pixels in the crop, in 8-bit gray.
- `SSIM(A,B)` is Wang SSIM on that crop (11×11 Gaussian, `k1=0.01`, `k2=0.03`, dynamic range 255). Implement with a 30-line NumPy kernel or skip SSIM if `L1` already decides. SSIM is the preregistered tie-break, not a dependency.
- `dom_hit` is true when `successor.semantic.diff.status == "complete"` and some `changes[]` entry's bounds intersect the crop, or when `visual.diff.changed_regions` intersects the crop.
- `masked_only` is true when every `changed_regions` rectangle is covered by the clock mask, the cursor mask, or a caret-sized box (≤4×16 px) centered on `p`.

**Effect class**

| Class | Rule | Router |
|---|---|---|
| `GEOMETRY` | `visual.diff.geometry_changed` or root bounds differ | Strong. Coordinates are stale. |
| `EFFECT` | `L1 ≥ τ_L1` or `SSIM ≤ τ_SSIM` or `dom_hit`, and not `masked_only` | Stay on the tier that just acted. |
| `NO_EFFECT` | Mutating action, successor present, `L1 < τ_L1` and `SSIM > τ_SSIM` and not `dom_hit`, after masks | Strong on the **next** completion. Reason `visual_noop`. |
| `AMBIGUOUS` | Diff `unreliable` / `unavailable`, images missing, or crop < 16×16 | Do not escalate on vision. Existing error / loop rules still apply. |
| `MASKED` | Only clock, cursor, or caret changed | Treat as no screen drift. Do not escalate. Do not count as progress for loop logic. |

**Freshness**

| Observation | Meaning | Router note (logged, not a new `state_id`) |
|---|---|---|
| New controller `state_id`, `d(H) ≤ δ_same` | Lease or re-capture, same picture | `visual_fresh=same_pixels` |
| Same or new id, `d(H) > δ_drift` outside masks | Real drift | `visual_fresh=drifted` → strong if the pending action is a visual click planned on the old hash |
| `d(H)` only inside masks | Clock / cursor | `visual_fresh=masked_motion` |

Default constants, locked before the pilot, calibration-frozen after the no-op fixture and before the confirmatory N=32:

- `r = 96` px (ablate 48 and 192)
- `τ_L1 = 6.0` gray levels (about 2.4% of full scale)
- `τ_SSIM = 0.97` (effect if SSIM drops to or below this)
- `δ_same = 4` bits, `δ_drift = 10` bits on 64-bit dHash
- Clock mask: top-right 180×48 of the **root** capture, overridable per fixture
- Cursor mask: 32×32 around `successor.visual.cursor` if present, else skip
- Two-strike: escalate on the second consecutive `NO_EFFECT` for click/drag; escalate on the first `NO_EFFECT` for type/hotkey/scroll. Rationale in §3.3.

The proxy never writes DONE, never edits `state_id`, and never tells the controller to accept an expired lease.

---

## 3. Architecture and algorithm

### 3.1 Where it sits

```
noca-agent  --OpenAI-->  leash_router.py  --+-->  RTX PRO 6000  Gemma-4-31B   (weak)
                                             +-->  GB300         GLM-5.3-Flash (strong)
                     reads prior tool JSON
                     (computer_action results already in messages)
```

NOCA core, controllers, and `VISUAL_STATE_TTL_MS` stay as in `c0b61d3`. The proxy already sits on `/chat/completions` and already logs tier, reason, latency, image count. `--visual-diff-verify` is a third flag beside `--escalate-vision`. The two flags are mutually exclusive in the pilot matrix so the arms stay interpretable. Production composition (vision escalate only after a noop) is Arm A2, which **replaces** unconditional vision escalation rather than stacking on it.

The router does not call the controller. It only sees what `noca-agent` already put in `messages`: assistant `tool_calls` and tool results. That is the "response history" constraint. If a live transcript shows the agent omits `successor.visual`, the same function diffs the last two `image_url` payloads in the message list (NOCA attaches the observation screenshot on the following turn). If neither source exists, class is `AMBIGUOUS` and behavior matches today's router. That failure mode is logged as `visual_source=absent` and is a kill input (§5), not a silent fallback to `--escalate-vision`.

### 3.2 Algorithm

Run inside `decide_route` after the planner/assessor check and **instead of** the `--escalate-vision` branch. Error-keyword escalation still wins first (a 409 is already a strong-tier turn).

```
function visual_route(messages) -> (tier, reason) or None:
    call = last assistant tool_call whose name contains "computer_action"
    result = tool message that answers call.id
    if call is None or result is None: return None
    actions = json(call.arguments).actions
    body = json(result.content)          # else AMBIGUOUS
    if body.http_in_text indicates 4xx/5xx: return None   # keyword path handles it
    for each action, result pair where action.action in MUTATING:
        p = point or rect center in capture_px
        diff = result.successor.visual.diff or body.final_successor.visual.diff
        sem  = result.successor.semantic.diff
        if diff.geometry_changed: return ("strong", "visual_geometry")
        regions = diff.changed_regions
        if regions all inside clock|cursor|caret: class = MASKED
        else if crop images available:
            L1, ssim = crop_metrics(I_pre, I_post, p, r=96)
            class = EFFECT if L1>=6 or ssim<=0.97 or region_hits(regions, p, r) or semantic_hit(sem, p)
                    else NO_EFFECT
        else if diff.change_score is present:
            class = EFFECT if change_score>=0.02 and not masked else NO_EFFECT
        else: class = AMBIGUOUS
    if any GEOMETRY: strong
    if any NO_EFFECT and strike_count(action.kind) reached: return ("strong", "visual_noop")
    if last screenshot dHash drifted AND this request is a visual computer turn
       planned against the old hash: return ("strong", "visual_drift")
    return None    # caller falls through to loop, depth, then weak
```

`strike_count`: per router process, keyed by a hash of the task's first user message plus action kind. Reset on `EFFECT` or on a strong-tier response. This is in-memory. A restarted proxy forgets strikes. Acceptable for the pilot (one task per process, matching `run_study.py`).

**Hash.** dHash: grayscale, mask rectangles filled with the crop median, resize to 9×8, compare each pixel with its right neighbor, pack 64 bits. Store on the router only: `{controller_state_id: (dhash, mono_ms)}` capped at 32 entries per TCP connection. Log Hamming distance. Do not inject the hash into the model prompt in the pilot. A prompt note would confound accuracy with routing. Prompt injection is a later arm, out of scope here.

**Mutual exclusion.** If `--visual-diff-verify` and the function returns None, a computer+image turn stays on the weak actor. That is the point of the arm.

### 3.3 Edge cases

| Case | Observation | Locked behavior |
|---|---|---|
| Intentional no-op | Click an already-selected radio, or click a text field that only moves the caret. `L1` inside the crop is ~0; a 2×12 caret may flicker. | Caret box is masked. First click `NO_EFFECT` increments a strike and **stays weak** (the model may have meant to focus). Second consecutive click/drag `NO_EFFECT` escalates. Type, hotkey, and scroll escalate on the first `NO_EFFECT` because those actions have a visible result on this benchmark when they hit. |
| Hover tooltip | Diff is a small text rect **outside** the 96px crop, or a rect that appears on one successor and is gone on the next observation's hash. | Outside-crop changes do not count as `EFFECT` for the click. If the only in-crop change is masked, class is `MASKED`. A tooltip over the click point that exceeds `τ_L1` can false-trigger `EFFECT` and **suppress** a needed escalation. That is measured on the fixture set, not argued away. |
| Animated cursor / clock | XOR specks every frame; panel clock in the top bar. | Cursor box and clock rect are excluded from `L1`, SSIM, and dHash. If `changed_regions` is non-empty and every region is inside those masks, class is `MASKED`. |
| Window focus or move | `geometry_changed` or root origin shifts. Matches the 77 stale errors in the TTL ablation. | `visual_geometry` → strong immediately, even when the click's crop changed. |
| Progress spinner / video | Large `L1` with no task progress. | Classed `EFFECT`, so we do **not** escalate. This can hide a missed click on a live animation. Kill criterion K5 uses a scripted fixture; the OSWorld-Local GUI set has no full-screen video. If a task is an animation, mark it `fixture_anim` and exclude it from the primary pass rate. |
| Batch of 20 actions | One NO_EFFECT in the batch. | Any strike-qualifying `NO_EFFECT` in the batch sets the flag. We do not try to partial-replay. |
| Semantic lane only | Browser `computer_action` with refs, no pixels. | Use `SemanticDiff`. A `complete` diff with zero `changes` is `NO_EFFECT`. Pixel metrics are not required. |
| Double-click that opens on the second click | First click of a pair may be a selection no-op. | Two-strike rule covers this. A single double-click action (`count: 2`) is one action; judge the successor once. |
| Idempotent replay | `replayed_result: true` | Ignore for strikes. The controller did not apply a new mutation. |

Debounce is the two-strike rule plus the mask, not a sleep inside the proxy. The proxy cannot take a second screenshot without calling the controller. A 400ms re-capture sidecar would be a second network client and is out of this pilot.

### 3.4 What we will not do

- No edit to `noca-agent`, controller TTL, evidence gate, or guardrails.
- No activation scraping (that would be a reimplementation of Wang et al.).
- No candidate sampling (CANDID) and no trained ADM head.
- No use of the diff as a DONE certificate. False-DONE remains an outcome metric. The completion gate stays NOCA's.

---

## 4. Hypotheses, matrix, statistics, kill criteria

### 4.1 Hypotheses

All tested on the frozen OSWorld-Local `gui_visual` 10 unless marked confirmatory. One fresh container per task. Same task order, same images, same `max` steps as Arm 3C. Power from 1 Hz `nvidia-smi` trapezoids on both GPUs, as in the Dec 18 study. Paired by `task_id`.

- **H1 (primary, pilot).** Adaptive visual-diff LEASH (Arm A2) passes at least **8/10** GUI tasks. Reactive LEASH-3B passed **3/10**.
- **H2 (primary, pilot).** A2 keeps at least **30%** of GUI-arm chat completions on the weak tier. Arm 3C kept **13.5% (18/133)**.
- **H3 (co-primary energy).** A2 `Wh/pass` is at most **7.76**, the solo GB300 figure, and within **+15% relative** of Arm 3C's **5.90** (ceiling **6.79 Wh/pass**).
- **H4 (safety of the lease).** A2 false-DONE rate is at most Arm 3C's **0/8** on the same evidence definition. Any false-DONE fails H4. TTL-120's **2/5** is the historical failure this arm must not repeat. We do not change TTL to chase H4.
- **H5 (mechanism).** Among clicks labeled `NO_EFFECT` by the locked thresholds, the fraction that a strong-tier replay of that single turn converts into `EFFECT` or a task pass is at least **0.50** (n reported). If this is below 0.50, the router is escalating on the wrong event.
- **H6 (confirmatory, not the pilot).** On a new 32-task GUI set written after the pilot and before the run, A2 is non-inferior to unconditional `--escalate-vision` by a **10 percentage-point** margin on pass rate, and superior by at least **15 percentage points** on weak-turn share versus that arm's weak-turn share on the same 32.

H1–H5 are pilot. They may be wrong and still teach. H6 is the only confirmatory test, and it is not run until thresholds are frozen and the 32 task texts are hashed in the receipt.

### 4.2 Factors held constant

- Models: weak `Gemma-4-31B-IT-NVFP4` on RTX PRO 6000; strong `GLM-5.3-Flash-NVFP4` on GB300 GPU 1.
- NOCA commit `c0b61d3`, `VISUAL_STATE_TTL_MS=30000`, official controllers, 1280×800 Xvfb.
- Router: existing planner, error, CANDID-loop, deep-horizon, and weak-fallback rules unchanged.
- No cloud calls. Synthetic desktop only.

### 4.3 Experimental matrix

| Arm | Routing | Role |
|---|---|---|
| B0 | Historical Gemma solo GUI | Published 3/10. Not re-run unless the container image changed. |
| B1 | Historical reactive LEASH-3B GUI | Published 3/10. Re-run only if we must pair logs click-by-click. |
| B2 | Historical `--escalate-vision` | Published 10/10, 13.5% weak, 5.90 Wh/pass, 0/8 false-DONE. |
| B3 | Historical GLM solo GUI | Published 10/10, 7.76 Wh/pass on the full 50. |
| **A2** | `--visual-diff-verify`, two-strike, masks, dHash drift rule, no `--escalate-vision` | **Primary pilot.** |
| A1 | A2 without the dHash drift rule (noop escalation only) | Ablation: freshness vs post-click effect. |
| A0 | A2 with strikes disabled (first `NO_EFFECT` escalates) | Ablation: two-strike cost. |
| A3 | A2 with `τ_L1 ∈ {3, 6, 12}` | Threshold. Run on the **fixture replay** first, not on 10 live tasks × 3. |
| A4 | A2 with `r ∈ {48, 96, 192}` | Crop. Fixture replay first. |
| A5 | A2 with clock and cursor masks off | Expected false `EFFECT` on the clock fixture. |
| A6 | Semantic `SemanticDiff` only, ignore pixels | Browser-like subset. |
| A7 | Pixels only, ignore semantic diff | Desktop GTK subset. |
| A8 | Unconditional `--escalate-vision` re-run | Only if B2 logs lack per-turn tier. Otherwise cite B2. |

**Fixture replay (before any GPU pilot).** Twenty scripted controller traces, no VLM: 5 true silent misses (click 40px off a button), 5 real button clicks, 3 caret-only focus clicks, 3 tooltip hovers, 2 clock-only frame pairs, 2 window moves. Thresholds A3/A4/A5 are chosen here to maximize Youden's J for `NO_EFFECT` vs `EFFECT`, with the constraint that window moves must classify `GEOMETRY` and clock-only must classify `MASKED`. The chosen `(τ_L1, τ_SSIM, r)` is written into the receipt **before** A2's live run. Live tasks do not retune it.

**Live pilot budget.** One A2 pass over `gui_visual` 10, plus A1 and A0 if A2 is not killed. That is 30 tasks, on the order of Arm 3C's wall clock (~75s/task reported for 3C, so about 40 minutes of GPU if the cluster is free), not a 50-task sweep.

### 4.4 Metrics

Logged per completion in the existing JSONL, plus:

- `visual_class`, `visual_reason`, `l1`, `ssim`, `dhash_dist`, `visual_source` (`successor_diff` | `image_pair` | `absent`), `strike`
- Task: pass/fail from the existing checker, false-DONE (model DONE while checker fails), stale-state 409 count, timeout count
- Energy: Wh total, Wh/pass, mean W per GPU, wall seconds
- Latency: weak ms, strong ms, router overhead ms (must stay under 20ms/turn excluding any image decode; decode time logged separately)
- Escalation precision: `visual_noop` turns whose **previous** action was a checker-relevant miss, judged by the task script's click target when the task has one, otherwise by H5's replay
- Weak-turn fraction: completions with `tier=weak` / all completions, same definition as 18/133

### 4.5 Statistics

Pilot N=10 is powered for a large paired gap and for almost nothing else. State that in the report. Do not call the pilot confirmatory.

**McNemar, exact, two-sided.** Pair tasks. `b` = A2 pass and baseline fail, `c` = A2 fail and baseline pass. `p = 2 * BinomialCDF(min(b,c); n=b+c, p=0.5)`, doubled probability on the observed tail, mid-p not used. Primary baseline is **B1 (3/10)**. A secondary table compares A2 to **B2 (10/10)**. With B1, if A2 goes 8/10 and the three B1 passes are a subset, then `b=5`, `c=0`, exact `p=0.0625` (two-sided) or `p=0.03125` one-sided. **H1 does not depend on p<0.05.** H1 is the preregistered pass count. The McNemar p is reported beside it. A claim of "significant improvement over reactive LEASH" requires `p<0.05` two-sided **or** the confirmatory N=32.

**Confirmatory N=32.** Chosen so a 40-point paired gain (pass probability 0.30 → 0.70, discordant mass 0.40) has about 80% power at two-sided α=0.05 under the standard McNemar normal approximation (`zα=1.96`, `zβ=0.84`). A 60-point gain is already visible at N=10; the extra tasks exist to bound the comparison against unconditional escalation, where the expected accuracy gap is small. Non-inferiority: one-sided paired test of `pass(A2) − pass(B2) > −0.10`. Weak-turn superiority: the turn is not a task-level pair, so use a cluster bootstrap (task as cluster, 10,000 resamples, seed 20261219) on the difference in weak-turn fraction. Report the interval. Do not treat turns as independent Bernoulli trials.

**False-DONE.** Report the count with the denominator of tasks that emitted DONE. No chi-square on a cell of size 0.

**Multiple looks.** Fixture threshold search is not a test of H1–H6. Only A2 on the frozen 10, and later A2 vs B2 on the frozen 32, spend the primary tests. Ablation arms are descriptive.

### 4.6 Failure modes and kill criteria

Stop the live pilot and write the negative result if any of these hit. Do not retune and re-run the same 10.

| ID | Kill | Why |
|---|---|---|
| K1 | A2 passes **≤6/10** | Did not move the 3/10 gap enough to justify the mechanism. 7/10 is a miss on H1 but not a kill; log it as H1 fail and still report H2–H5. |
| K2 | Weak-turn fraction **<20%** | Collapsed into unconditional escalation. The RTX PRO 6000 is still idle. H2 fails. |
| K3 | Any false-DONE, or stale-409 count above Arm 3C's on the same 10 | The hash path or the extra strong turns recreated the TTL-120 failure. |
| K4 | Wh/pass **>7.76** or router image-decode p95 **>100ms** on top of model time | Worse than just leaving the task on the GB300, or the diff ate the latency win. |
| K5 | On the fixture, clock-only frames classified `EFFECT` or true button clicks classified `NO_EFFECT` on **≥3/5** of that fixture class | Masks or thresholds are wrong. Do not start the GPU pilot. |
| K6 | `visual_source=absent` on **>50%** of mutating computer turns | The chat history does not contain the diff or the pixels. The zero-core-hack design has nothing to read. Stop and redesign the observation tap before more GPU time. |
| K7 | H5 replay rate **<0.50** with n≥8 noop escalations | Escalations are not aimed at silent misses. |

K5 and K6 are gates **before** the 10-task run. K1–K4, K7 are after.

---

## 5. Minimal implementation plan (<150 LOC)

All edits in [leash_router.py](/home/stephen/projects/RonanLabs/workspace/research/2026-12-18-noca-local-study/scripts/leash_router.py). No new package. Stdlib plus whatever is already importable in that environment. Prefer stdlib only: `zlib`/`binascii` are unnecessary; dHash and L1 are array loops over bytes decoded with `base64` and a tiny PPM/PNG path.

**PNG.** If `PIL` is already installed on the study host, use it. If not, do not add a dependency for the pilot: when `successor.visual.diff` has `change_score`, `changed_regions`, and `geometry_changed`, classify from those fields and skip pixel decode. That path is enough for K6 if the transcript carries the diff. Image-pair L1 is the fallback when `visual_source` would otherwise be `absent` and both messages contain `data:image/png;base64`. For that fallback, shell out once to `python3 -c` is forbidden; a 40-line PNG IDAT reader is not worth it. **Pilot rule:** implement field-based classification first (~90 lines). Add PIL crop L1 only if K6 would fire without it (~40 lines). SSIM waits until L1 and `change_score` disagree on the fixture.

**Line budget**

| Piece | Lines | Behavior |
|---|---|---|
| `parse_tool_payload(text)` | 25 | Strip code fences, `json.loads`, return dict or None. |
| `last_computer_exchange(messages)` | 30 | Walk from the end; pair `tool_call_id`. |
| `classify_effect(call, body)` | 45 | Table in §2.4 using `geometry_changed`, `changed_regions`, `change_score` (threshold 0.02 if score is 0–1), semantic `changes`, masks as rectangles. |
| `dhash_from_diff_regions` is the wrong function. `note_state_hash(body)` | 25 | If a prior image was hashed, store Hamming distance. Optional and skipped when K6's field path works. Hash the `change_regions` signature plus geometry tuple as a **structural fingerprint** when raw pixels are absent: `fp = (w, h, ox, oy, tuple(sorted regions))`. Same fingerprint ⇒ `same_pixels`. This is weaker than dHash and is labeled `visual_source=structural` so we do not pretend it sees the clock. |
| `decide_route` hook | 15 | New keyword-only `visual_diff_verify: bool`. If set, call `classify` and apply two-strike. Do not take the `escalate_vision` branch. |
| `argparse` + log fields | 15 | `--visual-diff-verify`. Log the fields in §4.4. |
| Strike dict | 10 | Module-level `dict` guarded by the existing lock. |

Target **130 lines** of new code, worst case **150** if the PIL fallback lands. No classes. No config file.

**CLI**

```
python3 leash_router.py \
  --mode leash --visual-diff-verify \
  --port 18090 \
  --weak-url ... --weak-model gemma-4-31b \
  --strong-url ... --strong-model glm-5.3-flash \
  --log runs/visual-diff-leash/router.jsonl
```

**Pilot sequence**

1. Unit-test `classify_effect` on 20 hand-written JSON fixtures (K5). No GPU.
2. Replay one saved Arm 3B GUI transcript through `decide_route` offline and print the reason histogram. Confirm `visual_source` is not `absent` (K6).
3. If K5 and K6 pass, one live A2 run of `gui_visual` 10 with TTL left at 30s.
4. Score with the existing checker. Fill H1–H5 and K1–K4, K7. Stop.

**Out of scope for this implementation:** prompt injection of the hash, controller changes, DONE gating, SEAM-24 clinical tasks, combining with `tx_gate.py`, candidate sampling, activation uncertainty, and the N=32 confirmatory set (designed after the pilot, run later).
