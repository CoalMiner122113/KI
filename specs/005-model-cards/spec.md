# Model cards and personal benchmarks

KI provides a card per local model artifact or quantization. Link each inference endpoint and evaluation to the exact artifact it used. Keep operator notes, measured performance and evaluation results in the card when the service is stopped.

| ID | Observable result |
| --- | --- |
| MC-01 | Register two quantizations of the same base model. Show distinct cards with display name, artifact identifier, source when known, format, quantization, local availability and associated endpoints. A moved file can be relinked after identity verification. |
| MC-02 | Add dated notes and observations about strengths, failures and suitable workloads. Record measured latency and generation throughput with units, model/runtime settings and hardware context. |
| MC-03 | Create a named, versioned personal benchmark containing cases, expected behavior and scoring rules. Run it against a selected model configuration through KI's normal run interface. Preserve case-level outcomes, errors, timings, suite version and decoding settings. |
| MC-04 | Compare two runs on the same suite version, inspect failed cases, and rerun a saved configuration. Preserve earlier results after editing a suite. Label incomplete runs and differences in settings. |

Proposed implementation order: artifact inventory and endpoint linking, editable notes, benchmark definitions and runner, comparison view. Verify with two artifact identities and a small synthetic suite including a deliberately failing case. Benchmark tasks follow KI scheduling and power policies. Suite contents, scoring modes and priority metrics await owner review.

## Evaluation tracks

Rank agent models on tool-call correctness and workflow completion. Maintain a separate coding-agent evaluation and ranking, recording the model, harness version, enabled tools and configuration together. Compare completed runs within a track and suite version under matched conditions. The owner will define fixtures, scoring, weights and tie handling later. Display unscored runs until a rubric exists.

MC-05. Inference opens with a visual runtime, model and endpoint route. A named profile persists its serving and sampling settings. The local view shows observed model and context. External OpenAI-compatible endpoints can advertise their models on request. Export a project OpenCode configuration, executable cURL request or generic connection JSON using the selected endpoint, model and budgets. Credentials are referenced by environment variable.

MC-06. The inference overview has a selectable outer runtime ring and a model ring scoped to that runtime. The center exposes the harness base URL, observed endpoint state, context window and applicable lifecycle actions. It distinguishes loaded context from the profile budget. External runtime lifecycle stays with its owner. Both rings and the detailed form share one selection.

MC-07. Start the authenticated loopback OpenCode server with the installed KI hub. An operator switch updates the shared KI project profile, limits and eligible sessions after the selected runtime reports ready. Background jobs and unsaved edits do not trigger sync. Block a switch exceeding the new input budget until the operator chooses to compact the affected conversation or keeps the current window. Preserve credentials, project instructions and permissions. Advertise only the loaded KI model in the KI project provider. Verify the provider default and limits before reporting sync.

## Managed runtime selection

MC-08. The outer ring selects the runtime. The inner ring, inventory, count, pagination and model suggestions show only that runtime's available artifacts. KI discovers complete GGUF sets for llama.cpp and quantized MLX chat bundles for oMLX under /Users/Shared/Models. Preserve registered IDs. Exclude missing shards, projectors and staging files. Keep external discovery scoped to the endpoint. Offer setup guidance when empty.

MC-09. Selection is a preview. Browsing, editing and saving never start or stop a service. Show the active runtime and model separately, even while browsing another runtime. Restore the last valid model per runtime when returning. Loading requires an explicit action. A missing runtime must be visible and must prevent loading without hiding downloaded models.

MC-10. A managed switch validates runtime, artifact, executable and context before interrupting inference. Retain queue, process ownership and Desktop safeguards. Serve only the loaded model through KI's existing endpoint. For oMLX, use a private configuration, inspect loaded status and count chat tokens through its tokenizer. Keep external endpoints operator-managed. Verify first with DeepSeek V4 Flash and Qwen fixtures.

## Evaluation pipeline

MC-11. Evaluate all installed shared models or one selected candidate against versioned synthetic Budget tasks. Allow only 65,536 and 131,072 total tokens, independently tune effort and output, and distinguish unsupported settings from failed and untested trials. Record the exact configuration, runtime, benchmark, artifact fingerprints and per-turn measurements.

MC-12. Isolate candidate files and synthetic data. Run Python checks with no network or production access. Reserve an idle inference slot, serialize runs, preserve production selection and restore it on failure or cancellation. Support scheduled starts, pause, resume and retained evidence.

MC-13. Score discovery, specification, planning, working code, tool calls, structured output, context retention, compliance and repair. Review anonymous synthetic evidence with gpt-6.3-astra at medium effort only. Score 60% deterministic, 30% independent review, 10% operator. Normalize the two automated components provisionally. A missing independent review yields no combined score. Retain first attempt and up to five corrections, ending at 90 with all gates satisfied.

MC-14. Expose Evaluations from navigation and Inference. Present original collectible model cards, comparable configurations, a context and effort matrix for each output cap, score deltas, run evidence and recommendations. Never estimate missing cells. Keep legacy benchmark results separate. Separate provisional scores and formal repeated trials. Changing defaults requires operator action.

MC-15. Run Budget submissions as analysis.py and test_analysis.py in an isolated projects/budget folder. Support module imports, __file__, the main guard and informational output. Require an executed assertion and successful completion. Keep scores from earlier runner versions separate.

MC-16. Saving an operator grade must preserve visibility of the final automated attempt in Automated mode. Combined mode uses only graded trials. Show the operator grade, automated result and weighted result separately in history. Include measured zeros and exclude interrupted, incompatible and untested trials from averages. These presentation changes must preserve prior benchmark identities.

MC-17. [KI Benchmark 2.0](../changes/ki-benchmark-2/spec.md) adds an evolving Budget project with discovery, maintenance, a change after planning and defect detection. Preserve older cohorts with their original grades. Use the versioned scoring and qualification rules in that spec.

MC-18. [Benchmark 2.1](../changes/ki-benchmark-recovery/spec.md) adds protected submissions, recoverable tool errors, sampling presets and observed resource metrics. Preserve previous evaluation histories.

MC-19. [Unsloth inference](../changes/ki-unsloth/spec.md) adds the pinned Unsloth Apple Silicon runtime and separate GGUF identities for Qwen4 and DeepSeek V4 Flash. Preserve historical records and original runtimes.

MC-20. [Evaluation score visibility](../changes/evaluation-score-visibility/spec.md) opens measured settings on model cards and surfaces recent results with their actual budgets, without changing scoring or trial identities.
