# KI Benchmark 2.1 · Recoverable evaluation runs

December 16, 2026. Revision 1. Owner `service/ki` in `platform/ki`. Extends [Benchmark 2.0](../ki-benchmark-2/spec.md) and MC-17. Keep the Budget task, hidden fixtures, independent reviewer, human weighting, isolation and existing run records. Give an agent a chance to correct a rejected action and preserve evidence when a later attempt regresses.

| ID | Acceptance |
| --- | --- |
| KR-01 | Retain all attempts and distinguish the first, most recent, strongest usable and selected submission. Prefer passes and protect working code against invalid, truncated, lower scoring or failing revisions. Continue repairs from the retained candidate with the latest failure feedback. Persist selection after review. Scores, gates, dimensions, displayed artifact and operator grading use the same selection. Keep disqualification binding and interrupted or unreviewed trials out of averages. |
| KR-02 | Give the agent actionable validation feedback on missing, malformed, unauthorized or incomplete reads. Permit two corrective tool turns before planning. Record requests, errors and successful reads. Accept only whitelisted synthetic files. Never inject unrequested contents. Allow the agent to revisit questions. Reduce tool credit for mistakes or irrelevant reads without permanently blocking an otherwise successful repair. |
| KR-03 | Distinguish formatting, functional evidence and agent actions. Permit one complete JSON object inside a Markdown fence to reach sandbox diagnostics while preserving a failed format gate. Record finish reasons, detect repeated text and avoid sending large invalid outputs back into the repair context. Cap QA at five repairs. Keep existing disqualification rules. |
| KR-04 | Provide separate selectable sampling presets for temperature 0.2, 1.0 and 0.6 with repetition penalty 1.1 on the last. Keep top P at 0.95. Combine with the existing thinking control including maximum effort where supported. Do not average mismatched settings, versions or harnesses. Preserve all older results and grades. |
| KR-05 | Record sampled system GPU allocation and usage, memory pressure and swap before and during runs separately from process RSS. Record repetition and capped turns. Show unavailable counters as unavailable. Do not infer private model consumption from system counters. |
| KR-06 | Run one development trial on Qwen3 Coder Next, Qwen4 35B, DeepSeek V4 Flash and Qwen3.8 27B at 65,536 total context, 16,384 output, default effort, temperature 1.0 and top P 0.95. Verify the recorded reviewer, selection, historical scores and runtime restoration. Avoid claims of isolated sampling effects because the harness also changed. |

## Selection and verification

Within a quality tier, keep the highest automated score with the earlier attempt winning ties. A passing candidate takes priority, followed by working code with its own tests passing, then other code demonstrating successful hidden behavior, then incomplete attempts. A later disqualification zeros the trial and leaves any earlier working artifact accessible for inspection only. Successful tool retries and extra reads cost points. Feedback includes validation errors and aggregate checks only. Missing reviews remain unscored.

The four-model comparison is a single development run per model. Three qualification repetitions remain mandatory. The low-temperature preset reproduces earlier sampling and the penalty preset supports a separate follow-up. A preset change never changes the operator's production settings.
