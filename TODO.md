# After the first KI pass

## Tool creation

- [x] **Tool builder.** Build a KI tool that takes a tool brief, scaffolds a draft Python tool and its manifest in a new workspace, and lets the operator edit parameters, run fixtures, inspect failures and promote a version using KI’s existing authoring controls. First demonstration: build a small deterministic tool, run it from the library, and invoke that same version through a local model.
- [ ] **Idea tool.** Capture a rough idea, ask clarifying questions and turn the answers into an editable brief with inputs, outputs, permissions, UI needs and acceptance examples. Hand the brief to the tool builder and link the resulting draft back to the idea. First demonstration: take one saved idea through to a runnable, tested draft.

## Service development

- [ ] **Service Builder.** Follow the [service-builder spec](specs/007-service-builder/spec.md) to standardize discovery, conflict checks, manifests, isolated builds, lifecycle tests and operator promotion. Apply it to Storylight after the synthetic service example.

## Tools and workloads

- [ ] **Budget.** Recover the Windows tool when the replacement PSU arrives. Inspect its custom screens, account summary and monthly/quarterly import workflow before specifying the port.
- [ ] **Storylight service and tools.** Add its local app server to Services. Add standalone text-processing and image-generation tools, each tagged by capability and linked to its Ollama or ComfyUI dependency. Show dependent tools from each service. Preserve Storylight’s project data and original UI.
- [x] **Storylight illustration workflow.** Implement the [revised project spec](<../../../Developer/KI Projects/storylight/specs/project-spec.md#proposed-illustration-workflow>) after the active MageTank_1 scene production finishes. Cover preparation before opening a book, scene and portrait progress, in-app ComfyUI edit previews, and fewer visible controls. Verify the production has finished before touching the live service.
- [ ] **Enhance Storylight preprocessing.** Prototype a Mac-local source index over books and collections for notebook-style questions with chapter and passage citations. Compare keyword and semantic retrieval within spoiler limits, including scene continuity. Separately benchmark a reusable chapter analysis pass for recap notes, world events, and scene candidates against current preparation. Measure initial and repeat runs, including index and analysis costs. See the [retrieval proposal](specs/020-storylight-context-retrieval/spec.md).
- [ ] **Agent harnesses and Tailscale services.** After the llama.cpp adapter, select the next service to manage and define its supported controls.

## Evaluation and clients

- [ ] **Agent-model ranking.** Define the tool-call and workflow suite, fixtures, scoring and tie handling. Show versioned results on model cards.
- [ ] **Coding-agent ranking.** Define a separate coding evaluation and record model, harness, configuration and independent project checks.
- [ ] **Private mobile access.** Connect an enrolled phone to the Mac API and verify operator controls and reconnect over cellular.
- [ ] **Tool-specific mobile apps.** Choose the first mobile workflow and build its focused interface on the shared API.
