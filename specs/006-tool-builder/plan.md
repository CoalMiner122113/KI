# Build and review

The local Qwen3-Coder-Next endpoint performs the implementation through OpenCode using KI's client credential. Give it an isolated copy of the runtime, tests and feature spec. Keep model-written files out of the active installation until review.

Use the existing sandbox runner for generation, draft execution and local-model invocation. The builder returns data through the run result. Only the authenticated operator API can materialize that data as a draft. Confirm the target ID is available inside the catalog write lock. Preserve original example input and expected output across generation.

Review model changes against TB-01 through TB-04, run the existing suite and new regressions, then deploy the reviewed runtime through the existing login service installer. For TB-05 use a synthetic deterministic tool brief with an additional input to detect a hardcoded sample. Record the model ID, active context, generated tool version and observed outputs.
