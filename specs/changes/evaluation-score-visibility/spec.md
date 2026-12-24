# Evaluation score visibility

December 17, 2026. Owner `service/ki`. Extends MC-14 and MC-16.

| Criterion | Acceptance |
| --- | --- |
| ES-01 | Opening Evaluations or a model link selects a recent measured configuration where available. Respect the requested model. Display the latest completed score per model for the selected benchmark, track and scoring mode, alongside its settings. |
| ES-02 | Let the operator open measured settings directly, including different output caps and thinking budgets. Manual edits keep their exact meaning. Untested combinations remain N/A and comparison means never combine settings, artifacts, harnesses, tracks or scoring modes. |
| ES-03 | Refresh externally completed results without overriding manual selections. Preserve automated scores after grading, zero scores, historical trials and the operator’s runtime and queue. Check desktop and phone widths. |
| ES-04 | Replace the benchmark and model dropdowns with directly selectable benchmarks and searchable model tiles. Distinguish current and read-only archive versions, including repeated suite names. Show runtime, model variant, latest matching score and settings, with untested models still selectable. Keep the other settings, exact scoring rules, links and consent controls intact. |
| ES-05 | Open individual trial details from the selected configuration. Preserve keyboard focus, search and selection during refresh. Verify phone and desktop layouts, unscored settings, older grades and that navigation never queues work or switches inference. |
