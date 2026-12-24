# Tool Builder

A KI operator writes a structured tool spec (name, purpose, input/output contracts, side effects, permissions, failure modes and acceptance criteria), supplies an example input and expected output, then generates an editable draft using the selected local model. The draft also has an optional executable visual workflow graph. Tool Builder is itself a published KI tool. Its input contract is suitable for the future Idea tool.

| ID | Acceptance |
| --- | --- |
| TB-01 | Existing and fresh catalogs acquire a published tool-builder exactly once. Existing operator drafts and versions survive startup. |
| TB-02 | Submit id, brief, sample and expected JSON through the library. Builder uses the sandbox infer(messages) bridge and produces a candidate containing Python run(data), input and output schemas, the supplied fixture and network disabled. Model failure or malformed output yields a failed run and no new catalog entry. |
| TB-03 | Review candidate source on the completed run. An explicit operator action creates a new unpublished draft. Reject invalid or colliding IDs including reserved UI routes. Never overwrite an existing tool. Generated source executes only through KI's scoped tool runner. |
| TB-04 | Operator can edit, test and promote the new draft using the existing workspace. Compare the actual test result to the supplied expected JSON and show pass or mismatch. Keep the expected fixture after routine draft edits. |
| TB-05 | A live demonstration creates a deterministic tool from a brief, tests its fixture, promotes it and obtains matching structured results by direct and local-model invocation. |
| TB-06 | Tool Builder edits the structured spec and visual DAG, displays generated Markdown, and stores both in the draft and each published version. |
| TB-07 | A tool can switch between Python source mode and graph mode. A graph-mode run executes supported tool, model, service and condition nodes through KI's queued run path. |

## Implementation and verification tasks

1. Implement a bundled builder tool and idempotent catalog registration. Use local inference to generate the candidate in an isolated tool run.
2. Add an operator-only create-from-result action with host-side schema, identifier, syntax and collision checks. Keep the network privilege off.
3. Integrate generation, candidate review and fixture comparison into the tools and run screens.
4. Run regression and negative cases, install on the Mac, and verify TB-05 through KI with Qwen3-Coder-Next at a confirmed 131072-token active context.
