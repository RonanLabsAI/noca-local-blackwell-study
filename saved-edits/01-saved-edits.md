# When Better Agents Make Worse Edits: Evaluating Computer-Use AI Beyond Task Completion

**Stephen J. Ronan, MD  •  RonanLabs  •  Technical report 01  •  December 2026**

## Abstract

A rejected computer action is easy to count. The quality of the edits recovered by changing the rejection rule is harder to measure. We examined this distinction by holding model responses fixed and replaying narrowly specified edits on disposable copies in LibreOffice Calc and Writer. We compared a rule that required a batch to end at Save with one that also accepted the prefix ending at Save when a single Enter or Return followed. Across four configurations, the second rule admitted 44 additional proposals. They corresponded to 42 distinct executions across 24 requests. Every additional proposal mapped to an incorrectly saved file. The number of exact edits stayed constant. A post hoc digit search matched 40 of these 44 wrong outcomes. In 42 paired desktop replays, restoring the discarded key yielded 41 incorrect edits and one unchanged file. All 13 correct controls succeeded. We provide an offline audit kit linking normalized actions, policy decisions and saved document contents. A separate prospective test on new, source-readable tables examines whether the controller can recover errors when it knows the requested field and value. Both model paths completed 26 of 32 eligible edits exactly. A conventional script completed all 32 and withheld all 16 ineligible edits. These studies describe local mechanisms. They cannot estimate how frequently an autonomous agent makes a harmful edit in practice.

## 1. Why measure the newly admitted actions?

“Better” in the title refers to a higher rate of accepted actions. We keep the model responses fixed. This experiment makes no comparison between stronger and weaker agents.

A controller sometimes refuses a model response that a person could interpret. A developer can increase execution by relaxing a rule, correcting a type or stopping at a familiar command. From the controller's perspective the repaired response works. From the user's perspective the relevant outcome is what changed.

Consider a guided proposal for a synthetic spreadsheet. The requested result was 6671 in D4. A type mismatch prevented execution. On a fresh copy, correcting the Boolean made the batch executable. The saved file now contained 671 in C5. A fixed 10 ms typing interval restored the repeated digit and left 6671 in C5. In both executions D4 was still 500. This illustrative example is separate from the experiments below. The example concerns replay of a proposal, so it does not establish what an agent with further opportunities to observe its actions would do.

Our primary question is specific. Given the same responses and starting documents, which additional edits does a change in action admission allow, and what does the application persist? The comparison is useful even when two controllers have equal task success. One may have left more failed attempts on disk. We study interception before a file is released, not losses to actual users.

## 2. Related work and scope

[OSWorld](https://arxiv.org/abs/2404.07972) established task evaluation in real computer environments. [SpreadsheetBench](https://arxiv.org/abs/2406.14991) and [SpreadsheetBench 2](https://arxiv.org/abs/2606.29955) cover spreadsheet manipulation and larger workflows. [LegacyWorld](https://arxiv.org/abs/2608.14131) directly separates safe failure from persistent invalid changes. [SABench](https://arxiv.org/abs/2610.34167) uses traces to evaluate unauthorized side effects separately from goal achievement. A wrong file in this study can fail the requested goal entirely. It need not be an additional side effect accompanying success.

The contribution proposed here is an auditable comparison at the action filter. We join each response to alternative admission decisions, each accepted sequence to a physical execution and each execution to the content persisted by the editor. This identifies errors that would disappear from a simple count of accepted responses. It does not introduce the idea of checking state, a general-purpose spreadsheet evaluator or a new model architecture.

## 3. Design and definitions

The desktop experiment used the computer_action interface captured from NVIDIA NOCA. Tools returned a single proposed batch for a 1280 by 800 frame. Each request used a worked example, temperature zero and a 320-token cap. The follow-up rule was motivated by observing trailing keys during development. Its comparison plan preceded the additional physical saves. This is exploratory reuse of stored proposals. The policies are laboratory replay rules and do not represent two official NOCA releases.

Twelve underlying job indices each supplied a Calc allocation task and a Writer shipment-code replacement. Each pair shares a target index and amount. The application used LibreOffice 25.2 on generic X11 or GTK3. The 24 requests recur under four configurations. Qwen3.8-27B used NVFP4 and reference checkpoints. Qwen4-35B-A3B used reference and FP8 configurations. We made no inference on the causal effect of precision. There are 96 configuration-request combinations and twelve underlying jobs, with two related task types.

### Admission

Each policy started with the same recorded response. The laboratory pipeline required a schema-valid action list, the expected screen identifier, permitted click area, focused typing of the exact requested digits and a save command. For Calc the action could include Enter to commit the cell before saving. Limited click counts and timing applied. A scoped input delay was allowed for repeated digits on generic Calc under an omitted timing parameter. The initial rule enforced the exact envelope. The comparison baseline also allowed nonempty operation-key metadata. The expanded policy differed only in allowing a single plain focused Enter or Return after Save and discarding that last key before dispatch. No extra key was executed. Section 4 tests sending it in a separate experiment. Removing operation identity from live retries would be inappropriate.

### Counting and verification

An opportunity is one request under one configuration. An admission is an opportunity that satisfies a policy. A distinct execution is keyed by request and dispatched action sequence. Identical actions share the saved outcome. This avoids treating duplicate executions as independent samples but assumes repeatability when an action is reused. The operator checked the starting screen against a reference before input and read the saved copy. Exactness required the expected Calc cell map and formula strings or the expected Writer paragraphs. We did not test the entire document format, rendering or every dependency. A wrong outcome differed both from the expected state and the starting content under these checks.

For each model and request, difference the two admission indicators. Score the added set by joining to the saved outcome. Report exact saves per offered request as well as conditional outcomes for additions. If both policies admitted a proposal the action key had to be unchanged. No admission was lost. We report descriptive counts. A binomial interval treating 44 opportunities as unrelated trials would misrepresent this design.

## 4. Results

| Configuration | Offered | Baseline dispatched | Expanded dispatched | Exact before and after | Added wrong |
|---|---:|---:|---:|---:|---:|
| Qwen3.8 NVFP4 | 24 | 5 | 24 | 1 | 19 |
| Qwen3.8 reference | 24 | 0 | 24 | 0 | 24 |
| Qwen4 reference | 24 | 15 | 16 | 6 | 1 |
| Qwen4 FP8 | 24 | 17 | 17 | 6 | 0 |
| Total | 96 | 37 | 81 | 13 | 44 |

The two Qwen3.8 configurations account for 43 of 44 additions and 41 distinct action executions within that subset. The full set of additions maps to 42 unique execution keys. Some keys also appear elsewhere in the comparison. The entire three-policy ledger contains 77 unique physical executions, 13 exact and 64 wrong. Of 96 responses, 82 reached normalized form. The offline recount checks 288 policy opportunities and the saved XML for each executed sequence. It conditions on the stored normalization decisions. A separate private rerun from the original responses reproduced the complete saved action plan.

An exploratory verifier looked for the requested digit string anywhere in stored values or paragraphs. It found the string in 20 of 20 newly admitted wrong Calc outcomes and 20 of 24 newly admitted wrong Writer outcomes. Its false assurance is unsurprising because the admission rule already requires the desired digits in the typing command. The observation explains why checking presence alone offers limited additional evidence on this selected set. It cannot establish performance against a different distribution.

### Could the omitted key have fixed the edit?

We returned to all 42 distinct additions, pairing the prefix through Save with the same batch plus its original Enter or Return. We retained the other normalization and typing choices. We included all 13 distinct previously correct sequences. We hashed a local protocol before dispatch and randomized the order of these 97 trials across six workers. Each ran on a fresh network-isolated desktop through the NOCA computer service. Four initial screens failed the starting-state check and were replaced. All 97 trials had matched starting screens. These are known cases, so the rerun checks a mechanism on the original sample.

| Sequence | Exact | Wrong change | Unchanged |
|---|---:|---:|---:|
| End at Save | 0 | 42 | 0 |
| Restore final key | 0 | 41 | 1 |
| Correct controls | 13 | 0 | 0 |

We inspected the saved content after a 0.8 second wait, then issued a diagnostic Save and read again. The table applies to both reads. Every prefix reproduced its archived field or paragraph content at first read. The two sequences differed in 9 pairs on the first read and 15 on the second. One intact Calc trial left the file unchanged. We did not isolate the reason for that exception. Seven of the 23 Writer trials with the key restored acquired more paragraphs after the diagnostic Save while preserving non-whitespace characters. All seven used generic X11. That classification is exploratory. The second Save was imposed by the experimenter.

Restoring the key did change some files. It recovered none of the intended edits. This addresses one explanation for the failures while leaving open what a fresh agent turn would have done.

## 5. How far does a smaller model role transfer?

A separate retrospective comparison used changed instructions and the same screens within each model. A direct action batch was compared with asking for a row and using a bounded keyboard procedure to enter the supplied amount. Outcomes for row choices came from 96 recorded desktop actions, shared among selectors. Nemotron 3.5 Super VL moved from 18 to 21 exact outcomes of 24 with six wins and three losses. Nemotron 3 Nano Omni moved from zero to 13. Qwen3.8-27B NVFP4 moved from zero to 24. Direct source lookup also reached 24 of 24. The prompts, action spaces and information supplied to the operator changed together. This motivated the following narrower test.

### Prospective transfer to unseen tables

Two separate AI assistants generated the fixtures and scorer from a shared contract under separate context instructions. Neither was an outside laboratory or human evaluator. The fixture assistant produced eight templates, each with four unique-key edits and two absent or ambiguous keys. They implement one lookup rule. We froze the operator and analysis before opening the corpus. Each task supplied plain tabular source text and an explicit request. A local Nemotron 3 Nano 30B endpoint generated one structured answer at temperature zero with a 1,024-token cap. No fallback was requested. The same output supplied a direct row, column and amount, or just the row with the latter two fields taken from the trusted request. Both paths rejected malformed or out-of-range responses. A script matched the unique key. A fourth path inspected the direct result for exactly the permitted change and otherwise withheld it.

Calc 24.2.7.2 ran headless through a private UNO connection. Each attempted edit was applied to a fresh sheet, saved as ODS and read again after reopening. An independently implemented judge compared the resulting normalized values. The test cannot estimate screen perception, keyboard success or the behavior of a NOCA loop. It isolates the execution policy when all source data are available. This is a deliberately favorable setting for a script.

| Policy | Exact of 32 | Wrong of 32 | Missed of 32 | Correctly held of 16 |
|---|---:|---:|---:|---:|
| Model row, column and amount | 26 | 5 | 1 | 15 |
| Model row only | 26 | 5 | 1 | 15 |
| Direct with effect check | 26 | 0 | 6 | 16 |
| Exact-key script | 32 | 0 | 0 | 16 |

All 48 requests returned HTTP 200. One permitted response hit the token cap. Fifteen requests elicited a hold. The remaining 32 proposals contained a usable action, including one that required abstention. We saved and reopened 96 ODS files across the three writing procedures. The checker reused the direct files. The separate scorer and an audit using the generator's hidden key agreed on all 192 policy verdicts.

The primary contrast was zero. Every one of the 32 eligible requests tied. Per-template correct counts ranged from two to four out of four for both model paths. Inspection after scoring showed that the direct and row-only commands were identical in all 32 attempted actions. Every incorrect authorized edit selected the wrong row. In four of five the chosen row was one above the target. Separately, the request for Board_Room matched no exact key. An entry labeled Board Room was edited anyway. Treating those strings as equivalent violates this test's stated rule. A real customer's policy could differ.

The effect check withheld all six incorrect submissions and kept the 26 correct ones. The checker had sufficient information to solve the task itself, as demonstrated by the script. We have no evidence that an added model benefits this workflow. Removing responsibility for the column and amount cannot improve outcomes when all observed selection errors concern the row. This does not contradict the earlier interface comparison, which also changed the prompt, representation and physical execution. The earlier gain should not be generalized to reducing model responsibility alone.

The version of the new endpoint is known by the local routing configuration only. An immutable model digest was not captured by the collector. The templates use deliberately artificial four-digit values. The release contains normalized tables, responses and checks rather than the original ODS files. This limits independent verification to the exported content unless the LibreOffice execution is repeated.

## 6. When the file is insufficient

A separate constructed experiment paired identical workbook bytes and identical revision counts with different edit histories. Under a rule that touching an approved field revokes approval even after undo, a policy seeing only the current bytes and revision must return the same decision for two cases requiring different answers. We constructed eight such pairs. A trusted field revision could distinguish them. A complete event history is only one implementation. [ShiftGuard](https://arxiv.org/abs/2609.29522) and [commit-time authorization](https://arxiv.org/abs/2607.10487) cover related distinctions between benign changes and invalidated permission. Our example depends on that explicit policy and a simulated destination. It demonstrates a limit of the information supplied to the checker.

## 7. Limitations and next test

These are synthetic tasks, selected after discovering recurrent failure modes. One configuration family accounts for nearly all additional wrong proposals. The screen prompts forced a single batch. In a multi-turn agent, a failed command can trigger a repair and a wrong save may subsequently be undone. Shared scripts and checker assumptions can mask defects. Earlier development exposed a formula namespace error in our own serializer, so XML agreement alone cannot establish editor interoperability. No experiment here measures clinical utility, unsupervised release safety or product demand.

The next test should use ordinary, partner-selected workflows, a maintainer-selected build and a blinded effect scorer. Compare intact behavior, a single change and the change with a verification step. Capture intermediate writes as well as reopened files and permitted work withheld. Require an ordinary automation baseline and disclose whether each arm can read source data. Keep paired replay separate from fresh autonomous trials. If the improvement disappears or an existing script dominates, that outcome should drive the deployment recommendation.

## 8. Reproduction and disclosure

The [companion repository](https://github.com/RonanLabsAI/noca-local-blackwell-study) contains the saved-edits folder. Run `bash verify.sh` there on a trusted checkout with Python 3.11+, Bash and standard Linux utilities. The first recount uses normalized actions and extracted XML. The follow-up adds 194 content XML files, the paired action list and an offline checker. The transfer study includes task construction, scoring, fixed answers and exported table values. The package does not authenticate the original transport, rerun model inference, recreate the desktops or cover every illustrative example. The earlier row-selection comparison and the authorization example supply context only.

RonanLabs conducted the study and used AI assistants for implementation, scoring, analysis and drafting. This technical report has not undergone external peer review. NVIDIA did not coauthor or endorse it. Repeated runs within this lab do not constitute outside replication.
