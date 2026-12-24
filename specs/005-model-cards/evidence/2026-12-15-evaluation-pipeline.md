# Evaluation pipeline verification

December 15, 2026. KI platform at 275ec691bbe35b45346f0e8e2322747c4e8ad977 with existing working tree changes. Implementation in ki/evaluations.py, eval_budget.py, eval_runtime.py, eval_review.py, server.py, service.py and ki/web. Source only.

| Criteria | Scope | Command or check | Result |
| --- | --- | --- | --- |
| MC-11, MC-12, MC-13, MC-14 | KI checkout | `python3 -m unittest discover -s tests` | Exit 0. 148 tests. Includes an isolated loopback candidate subprocess, real Python sandbox, model restoration fixture, reviewer failure, pause and cancellation, interrupted records, AC constraint, three synthetic tracks, context validation, limits and scoring. |
| MC-14 | KI checkout | `node --check ki/web/evaluations.js && node --check ki/web/app.js && node --check ki/web/inference.js` | Exit 0. |
| MC-11, MC-12, MC-13, MC-14 | KI checkout | `python3 scripts/check_specs.py --strict specs/005-model-cards` | Exit 0. |
| MC-11 | Disposable KI database | Discover shared artifacts, enqueue baseline and one-setting variations with 65,536 context and 16,384 output. Validate launch recipes without starting a worker. | Exit 0. Five model bundles and 46 configurations. No production trial enqueued. |
| MC-13 | Synthetic reviewer smoke | Call ki.eval_review.review on an intentionally incomplete response via Codex exec. | Exit 0. Valid structured rubric with gpt-6.3-astra and medium reasoning requested. This check was independent of the local candidates. |
| MC-14 | Disposable WebKit server | `bash browser.sh` at 1280 and 390 px | Exit 0. Checked zero, N/A, pinned baseline difference, output cap, consent, queue, cancel, pause, evidence and page width. Screenshots are illustrative fixtures. |

The first staging regression lacked AGENTS.md and failed the source directory check. The owning checkout passed. A socket creation check was corrected to test binding. The sandbox denied binding, reading an unrelated file and local writes.

## Using the pipeline

Evaluations starts with the Budget exercise. Choose a model, context, thinking budget, output cap and track. The selector previews scores only. Pin a measured baseline before switching settings. Changing model, scoring mode or track clears the baseline. Scores require the current benchmark, harness and runtime/artifact fingerprint. Each trial stores shard hashes. An automated score is provisional. Inspect evidence to supply the optional human grade. Qualification and holdout vary the synthetic fixtures and include a retrieval probe. Three passing qualification trials enable role suggestions. Suggestions never change assignments.

The queue requires affirmative consent to send synthetic work to Codex. The reviewer is a new ephemeral invocation per attempt. A missing review leaves a failed trial with evidence. Pausing takes effect between trials. Cancellation may wait for the current review. Each trial needs exclusive local inference and restores the prior managed model after the candidate exits. Restoration failure pauses the queue. An interrupted trial is retained, not silently resumed.

## Acceptance remaining

Run physical 64K and 128K trials under each installed runtime after deployment. Check runtime-specific thinking enforcement, memory pressure, tool templates and successful production restoration. The shipping suite exercises one synthetic Python Budget project, with three fixture tracks. It does not certify general repository editing or complete application delivery. Measurements cover wall time, reported token usage, load time and sampled resident memory. Energy, thermal data and streaming first-token timing are outside this implementation.
