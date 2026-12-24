---
name: build-tool
description: Plan a new KI tool when a change needs a callable operation with a verifiable example.
---

Choose an existing registered target for refinements. For a new tool, include a contract in the proposal's builds array with kind "tool", a lowercase id, spec, sample input in sample, and its exact expected result in expected. The spec includes name, purpose, inputs and outputs (JSON Schemas), side_effects, permissions, failure_modes and acceptance. Use a deterministic example that exercises the requested behavior. Record unresolved requirements in questions. KI dispatches the skill after the operator approves the revision.
