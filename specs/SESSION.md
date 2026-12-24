# KI session context

KI is the local AI hub on this Mac. The operator uses KI to configure inference, see what is actually running, and read or write versioned Markdown specs. The chosen coding harness owns spec-driven planning, code changes and verification.

## Where work lives

- `~/Developer/KI` is the multi-repository workspace. Its `AGENTS.md` routes work to the owning checkout.
- `~/Developer/KI/platform/ki` is the hub source. Start with its `README.md` and `AGENTS.md`. The web interface lives in `ki/web/` and its API in `ki/server.py`.
- KI Specs writes change documents under `specs/changes/<change-id>/spec.md` in the initiating project. For a handoff, read the identified spec and revision, resolve the component owner, and use that revision’s acceptance criteria. When several specs fit, ask which one the operator means.
- Feature requirements and verification evidence live under `specs/` in the owning checkout. Use `specs/PROCESS.md` in the hub for the development procedure. Preserve local edits and commit or deploy when the operator requests it.

## Inference on this Mac

The harness-facing KI base URL is `http://127.0.0.1:18765/v1`. The Inference wheel shows the selected runtime and model, the advertised endpoint, and loaded or configured context. Use the wheel or KI’s authenticated `GET /v1/models` for the current serving model. A saved harness profile can name a different model than the one loaded.

The llama.cpp backend listens on port 18080. The KI-managed OpenCode session server listens on port 18766. Use the KI client credential for inference. Keep the operator credential for KI’s administrative interface. Keep credential values out of specs, Git and transcripts.

## Handoff at the end of a change

Record the owning files, the acceptance checks exercised, their results and anything still unverified. Use isolated fixtures for lifecycle tests. Report deployment separately from source changes.
