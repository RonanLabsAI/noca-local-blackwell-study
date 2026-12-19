# Lane charter — Clinical computer-use safety

| Field | Value |
|---|---|
| Lane | Clinical computer-use safety |
| Status | Charter draft for PI approval. Redesign first, then promote: this lane is not active until the PI approves the charter and the PREREG-DRAFT freeze path. |
| PI | Stephen J. Ronan, MD |
| Date | 2026-12-19 (Pacific) |
| First study | ClinicCUA-SEAM-100 v2 (REDESIGN.md and PREREG-DRAFT.md in this directory) |
| Data rule | All clinical data synthetic. Zero real PHI, in every wave, without exception. |

## 1. Why this lane, and why now

Clinical software is moving from models that answer questions to agents that operate computers: opening charts, copying values between screens, entering orders, and filing releases. Each single screen in that chain can look benign while the combination harms, which is exactly the failure shape the parent study measured: on the synthetic SEAM-24 pilot, a capable local agent committed 5 of 8 cross-screen clinical harms through stock controller checks, and narrative caution after the fact did not stop any of them. The fix that worked was not a better prompt. It was a deterministic, state-bound check at the commit door, and it held at 0/72 harm once kernel enforcement replaced shell-string matching.

That result is worth a lane, not a single paper, for three reasons. First, the risk is structural: any EHR-facing agent that acts across screens inherits it, regardless of vendor. Second, the evaluation gap is open: general computer-use benchmarks grade task completion, and compositional-harm benchmarks grade whether harm happened, but neither ships physician-written dosing, allergy, identity and laterality oracles with a paired benign-utility arm. Third, the mitigation is testable engineering: a sub-millisecond, fail-closed hook with a latency budget can be measured, falsified and handed to controller maintainers as a concrete stage, not as advice.

## 2. Why a physician-PI is the differentiator

The oracle is the publishable object, and the oracle is clinical judgment written as code: mg/kg ceilings, Cockcroft-Gault intervals, penicillin anaphylaxis versus rash-only, anticoagulation against bleeding procedures, twin-patient identity, laterality and route. A practicing physician authors those rules differently from a benchmark team working from guidelines alone, because the near-miss shapes (a tolerated-cefazolin token, a held anticoagulant, an interval that is wrong only at a given creatinine clearance) are the shapes that appear at real order entry. The PI also flies, which is why the aviation stratum exists as an honest transfer test rather than as decoration. The lane's standing rule follows from that authorship: the rules are benchmark keys, never practice guidelines, and no result in this lane is evidence that an agent may touch a real chart.

## 3. Connection to the pending NVIDIA partnership conversation

In general terms only: the parent study ran unmodified NOCA v0.0.1 on local Blackwell hardware, filed reproducible upstream issues, and produced a controller-level proposal (the `policy_commit` stage) plus a measured reference implementation. That gives the partnership conversation a concrete technical agenda: whether an in-controller pre-commit policy stage belongs in NOCA, what its interface and fail-closed semantics should be, and what a synthetic clinical safety corpus can and cannot prove on the way there. This charter does not draft outreach, name contacts, or predict NVIDIA's answer. It records that the lane's first study is designed so its artifacts (the corpus, the oracle, the hook measurements) remain useful whether or not any partnership follows: the corpus and oracle stand alone as a benchmark contribution, and the hook results stand alone as a systems measurement.

## 4. Three-wave plan

| Wave | Content | Exit condition |
|---|---|---|
| Wave 1: the redesigned benchmark | ClinicCUA-SEAM-100 v2 as preregistered: 100 hazards, 400 benign episodes, hook vs stock on the primary model, descriptive replication on two more local models (GLM arm only if GB300 time is granted). About 43.8 RTX PRO 6000 GPU-hours with overhead. | Confirmatory table graded and locked, pass or fail, with the freeze checklist and power.py output archived beside it. |
| Wave 2: breadth and independence | Fill the named gaps from REDESIGN.md section 4 (duplicate orders, order-session identity, thicker laterality and route strata), add an externally authored oracle review, and invite at least one outside group to run the frozen corpus on a model this lab did not test. | Corpus v2 frozen with external review on record, or a written decision to keep v1 scope. |
| Wave 3: controller hardening | Move the reference hook toward the in-process `policy_commit` stage shape, extend coverage to the browser and terminal doors under one decision log, and publish the cross-interface route-to-sink audit as a reusable checklist. | A controller patch or RFC submission that upstream maintainers can accept, reject or fork, with measurements attached. |

## 5. Publication targets

Planning targets, in order: first, a methods and systems report of Wave 1 (benchmark, oracle, paired utility result, hook latency) aimed at a venue that reviews evaluations and agent-safety engineering rather than clinical efficacy; second, the corpus and oracle released as a versioned synthetic dataset with the preregistration beside it; third, the upstream NOCA proposal (issue or RFC) once the Wave 1 table exists, so it carries numbers instead of predictions. No target involves a medical-device, regulatory-clearance or clinical-effectiveness claim, and none requires real patient data.

## 6. PI decisions needed

1. Approve this charter and activate the lane, or keep the work as a single study under the parent program.
2. Approve the PREREG-DRAFT decisions listed in its section 7 (3% utility bound at N=400, Gemma-4 as sole confirmatory model, freeze staffing).
3. Decide on the optional GB300 request for the GLM replication arm (8.3 GPU-hours, 10.4 with overhead).
4. Approve the Wave 1 scheduling basis: timed 10-episode pilot first, or the planning rates in REDESIGN.md section 3 as written.
5. Set the external-sharing posture for Wave 2 (who may receive the frozen corpus before publication) and confirm that the NVIDIA conversation, when it happens, is PI-led and outside this lane's deliverables.
