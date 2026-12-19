# Hermes Agent vs. NVIDIA NOCA: Trust-Boundary Diff & Safe Composition

**Scope:** Architecture analysis for RonanLabs Threadripper + Blackwell Stations/Sparks fleet (`2026-12-18`).  
**Verdict (Unanimous 3-Lab Council — Claude Fable 5.2, Muse Wonder Full 1.0, Grok 4.7):** Do **not** build a consumer "Grok Bot / Duet / Muse" clone on NOCA (`3/10`). Keep **Hermes Agent** as the personal front door (Discord/Telegram, memory, cron) and treat **NOCA** as a detached execution kernel for disposable VMs (`7–8/10` as a local open-VLM GPU research program).

---

## 1. Side-by-Side Trust-Boundary Diff

| Dimension | Hermes Agent (Resident Assistant) | NVIDIA NOCA v0.0.1 (Detached Execution Kernel) |
|---|---|---|
| **Trust domains** | **1 domain:** model, provider keys, long-term memory, self-improving skills, Discord/Telegram input, and host desktop CUA (`trycua`) share one host process. | **3 domains:** (1) sandboxed `noca-agent` proposes; (2) host router `:8090` holds LLM provider keys; (3) target VM controllers `:8000–8002` execute via mTLS/bearer against a separate OS. |
| **Action freshness** | Unversioned host screenshots/clicks — stale-screen TOCTOU window is open if model thinks for 10–30s. | Every GUI/browser action binds to a versioned `state_id` (`HTTP 409` on drift or TTL expiry) plus write-ahead SQLite ledger. |
| **Completion verification** | Free-form assistant reply. | Evidence-cited completion gate (`propose_plan` -> executor -> `assess`). **Measured flaw:** checks citation *eligibility*, not *relevance* (`16.7%` false-`DONE` on 3B-active local VLM; `5/8` clinical harms passed stock gates on `Gemma-4-31B`). |
| **Prompt injection blast radius** | High: an injected web page or Discord message can steer host clicks, exfiltrate credentials, and poison persistent memory/skills. | Contained to the disposable target VM — **except** (a) target VM session cookies/credentials inside the VM are exposed to the sandbox, and (b) NeMo Guardrails rejects images (`HTTP 400`) and never inspects screen content. |
| **What it is great at** | 24/7 personal presence, cron pipelines (AviatorIQ), chat UX, persistent preferences. | Parallel disposable VM fleets (19 concurrent Ubuntu desktop targets verified on Threadripper), legacy thick-client GUI apps with no API, air-gapped zero-egress execution. |

---

## 2. How to Compose Them Safely (One Direction Only)

```text
[Discord / Cron / User]
         │
         ▼
  Hermes Agent (Front Door: triage, scheduling, routing)
         │  Hands off a bounded task spec via NOCA CLI (NOT Lite mode)
         │  NO target VM bearer tokens, NO raw screenshots, NO DONE text written into Hermes skills
         ▼
  NOCA Host Coordinator + External tx_gate (Policy / Invariant Proxy)
         │  Local-only LLM routing (Stations / Sparks; firewall default-deny cloud egress for sensitive tasks)
         ▼
  Disposable Target VM (Ubuntu/Windows, wiped after task, read-only bind mounts for protected files)
```

### Non-Negotiable Integration Rules
1. **Disable Hermes host CUA (`trycua`)** for any target NOCA can reach; never keep an unsafe host bypass next to the isolated path.
2. **Call full NOCA CLI, not Lite mode** from Hermes — Lite mode drops the planner, assessor, and evidence gate, collapsing NOCA to a raw click API.
3. **Never persist screenshots, target DOM text, or `DONE` traces into Hermes memory or self-improving skills** — otherwise a single evidence-eligible mistake or screen-borne injection gets frozen into a recurring skill across all future runs.
4. **Never route clinical/PHI or live aviation targets through Hermes Discord or unattended cron:**
   - Zero real PHI until synthetic SEAM cross-screen tests pass `100%` with deterministic controller-side policy gates + OS-level read-only mounts + firewall-enforced zero cloud egress.
   - Aviation workflows remain strictly read-only (`state_id` catches stale UI frames, not stale NOTAMs or weather).
