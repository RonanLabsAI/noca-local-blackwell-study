# What did the editor save?

[Read the report](01-saved-edits.md) · [PDF](01-saved-edits.pdf) · [Paired protocol](paired-plan.md)

Changing a laboratory admission rule allowed 44 additional proposals. Each mapped to an incorrect saved change. The two Qwen3.8 configurations account for 43. Restoring the final key in 42 distinct paired replays produced zero exact edits. All 13 correct controls passed. This follow-up uses synthetic local tasks and fixed responses. It is separate from the original study's run counts.

## Check the evidence offline

From this folder on a trusted Linux checkout run `bash verify.sh`. Use Python 3.11 or later with assertions enabled, Bash, coreutils and unzip. No GPU, service or credentials are required. The script verifies the package, extracts into a temporary directory, runs only the offline checks, then removes its own temporary directory. Do not dispatch recorded actions or run the optional model collector.

- `acceptance.zip` contains the action and saved-content recount. The first count of 43 is the Qwen3.8 subset. The second count of 44 covers all four configurations. Repeated actions can share one of 77 original saves.
- `paired.zip` contains the action lists and both XML reads for 97 new executions. The checker compares the actions to the earlier ledger, computes outcomes against original and expected contents, and compares each pair. The 42 pairs reuse existing tasks.
- `transfer.zip` tests a different question on 48 new text-accessible tables. Its checks use exported observations. A count of zero ODS archives refers to this export. The original run reopened 96 files.

These checks audit stored evidence. They cannot independently validate screen captures, the endpoint identity, rejected raw responses, every XML feature, or a fresh agent trajectory. The report describes additional context for which these archives provide no receipts. There is no clinical data or EditCheck product distribution here. This is independent RonanLabs research. References to NVIDIA identify software and hardware used.

The transfer verification wrapper compares parsed JSON objects because the original analysis can emit keys in different orders. The frozen analysis and judgments are unchanged.
