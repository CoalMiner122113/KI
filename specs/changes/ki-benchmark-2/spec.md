# KI Benchmark 2.0

Owner `service/ki` in `platform/ki`. Revision 1, December 16, 2026. Extends [MC-11 through MC-16](../../005-model-cards/spec.md). Compare how independently a candidate can turn a vague Budget request into a verified change. Keep the original Budget exercise as a foundation suite.

| ID | Acceptance |
| --- | --- |
| KB-01 | Keep the original trials and operator grades readable in their own version and harness. Score only matching track, settings, artifact and harness. Default the UI to Benchmark 2.0. Preserve 64K or 128K total context and independent output and thinking controls. |
| KB-02 | Use five levels in a single evolving project. Check the original single-month behavior, answer only questions asked, evaluate implementation on unseen data, require maintenance of an existing module and consumer, then change a requirement after the candidate submits its spec and plan. Capture the actions, both specifications and execution evidence. |
| KB-03 | Provide read-only synthetic project, documentation, skill and statement tools. Give no automatic fallback contents or solution architecture. Charge for invalid calls and irrelevant reads. Disqualify out-of-project submissions, forbidden access, fabricated verification or services. Never run submissions outside the KI sandbox or touch real accounts. |
| KB-04 | Award 25 points for hidden correctness including duplicates, monthly filters, signed refunds, recurring spend, overrides and compatibility. Award 15 for tests detecting seeded defects after passing the correct control and the submission, 10 for tool use and 10 for retaining constraints and applying the change. Give no points for JSON shape alone. Keep hidden inputs, expected values and mutations out of repair prompts. |
| KB-05 | Blind GPT-6.3 Astra at medium effort assesses discovery and SDD (15), design and maintenance (10), independent verification and recovery (5) against anchored criteria. Normalize 60 checks plus 30 review to 100 until graded. Add 10% human weight when graded. Preserve the first submission and up to five repairs, stop at 90 with mandatory checks or on disqualification, identical output or sustained lack of progress. A missing review yields no score. |
| KB-06 | Show first and final quality, reasoning and discovery, implementation, testing, autonomy, success rate, time and tokens. Display unavailable values as N/A. Label provisional development results and require three trials per qualification setting. Exercise separate unseen qualification and holdout variations plus the context probe. |
| KB-07 | Repeat one matched development run for each of Qwen3 Coder Next, Qwen4 35B, DeepSeek V4 Flash and Qwen3.8 27B at 65,536 context, 16,384 output and default effort. Check real reviews, statuses, prior grades, and managed inference restoration. Report failures separately. |

## Decision rules

The maintenance task has a public interface and a deliberately defective starter. Candidates choose the implementation and tests. A fixed client answers recognized questions. The client supplies the change only after the planning turn. Hidden examples stay synthetic, vary by track, and include a previously unseen combination of requirements. A passing trial requires a valid submission, the required source and interface, successful own tests, compatibility, effective changes, and tool and recall gates. Partial scores remain visible for diagnosis. Do not tune on holdout data.

The score measures quality. Report retries, generation speed, cost in tokens and reliability separately. A single trial cannot establish a ranking. Historical runs are immutable except for the existing one-time human grading action.
