# Creator service spec review

The current specification describes the path from a saved artifact spec to a checked candidate. The largest gap is the earlier path from a person's idea to a durable, reviewable project spec. The directory and approval checks give that path a useful foundation.

| Finding | Current behavior | Proposed acceptance check |
| --- | --- | --- |
| CR-01. The project lacks a brief. | Project context passed to the model is its title, saved artifact specs, and the last twelve chat messages. Goals, agreed decisions, open questions, and exclusions have no durable project document. See [chat context](../../ki/creator.py#L252). | Describe a project, answer a clarification, then continue past twelve messages and reopen the project. The approved goal and earlier decision remain in a reviewable brief and are used when a new spec is drafted. |
| CR-02. Discovery requires build details too early. | A proposal carries builder inputs such as JSON Schema, fixtures, or a loopback port. Schema repair helps with one failure, and there is no requirements-only draft with unresolved build details. See [proposal validation](../../ki/creator.py#L178) and [builder requirements](../../ki/build_specs.py#L26). | Describe an outcome without naming a tool, port, or data format. Creator presents a readable requirements draft and marks unresolved decisions. It can retain that draft even if a builder contract is invalid. A separate readiness check requires valid contracts and fixtures before build approval. |
| CR-03. The directory groups artifacts but does not show how they form a project. | The directory groups tools, services, and proposals. The build workflow approves one spec at a time and project-wide dependencies are outside the current scope. See [directory](../../ki/web/app.js#L552) and [initial scope](spec.md#initial-scope). | A project with an importer and a reporting service shows both specs, their relationship, and the approved revision of each. A dependent build identifies its missing prerequisite before entering the queue. |
| CR-04. Task QA and product acceptance have different evidence. | QA reviews the task plan. The built artifact then gets a tool fixture or service lifecycle checks. There is no result for each acceptance criterion. See [plan QA](../../ki/creator.py#L306) and [artifact checks](../../ki/creator.py#L450). | Give a service one behavior criterion beyond readiness. A green health check leaves that criterion pending until an executable check or a recorded manual review covers it. Delivery lists the candidate revision, what ran, and what still needs review. |
| CR-05. The spec lacks repeatable acceptance evidence for the conversation. | The Creator directory has a spec but lacks a plan, task list, and checked-in evidence for the end-to-end interaction. Prior verification used synthetic model responses. | Capture a run with KI's actual active model from a plain-language idea through clarification, spec review, task approval, and a checked candidate. Record recovery from one invalid proposal in the same run. |

For the next revision, put the project brief at the top of the directory and distinguish a requirements draft, a build-ready spec revision, and an approved task plan. Keep separate final publication. Start with one artifact so the experience can be exercised end to end before adding project-wide scheduling.

## Workspace task QA

On November 20, 2026, Qwen3-Coder-Next reviewed the initial workspace plan in a fresh local inference request. Its [review output](evidence/2026-11-20-local-plan-review.md) is retained separately. The plan and backlog were checked against the spec and the existing Creator paths.

| Finding | Disposition |
| --- | --- |
| Separate-tab authentication | Confirmed that the new tab must work with empty session storage. The plan already calls for the local unlock screen and deep-link restoration. T01 explicitly verifies that path. |
| Legacy approval can start a build | Named the existing endpoint and specified a conflict response for migrated projects. QA has no builder side effect in the new workflow. T05 covers the old endpoint and stale tabs. |
| Concurrent or stale mutations | Added conditional writes with a conflict response and durable operation receipts. T06 covers duplicate submission and recovery after a crash following enqueue. |
| Prototype and diagram resource loading | Limited the first preview format to declarative screens and local transitions. The plan now calls for renderer-level network restrictions and rejection checks. T04 covers isolation as well as the document fallback. |

The dependency and acceptance audit passed for all seven tasks, six workspace criteria, and five earlier review findings. No blocking issue remains in the reviewed plan. Implementation acceptance still requires the executable checks, the browser walkthrough and a full run using the active local model.

## Repository task QA

On November 21, 2026, Qwen3-Coder-Next reviewed the reconciled project repository plan in a fresh request. The [model's findings](evidence/2026-11-21-repository-plan-qa.md) are retained. Task reconciliation defined provisioning recovery, explicit migration, Git checkpoint receipts, scoped changes, OpenCode checkout ownership, and provenance from the approved checkout to KI's checked candidate.

| Finding | Disposition |
| --- | --- |
| Failed or interrupted commits need a defined recovery state. | T05 distinguishes a failed checkpoint from a completed one, verifies the user's files and index remain intact, and reuses the same receipt after restart. T00 covers the related directory-to-catalog provisioning recovery. |
| Unrelated staged files need an observable preservation check. | T05 and T06 verify that scoped checkpoints exclude and preserve unrelated staged and unstaged work. The disposable Git fixture exercised the successful commit case. The failure and restart cases remain acceptance checks for the implementation. |
| Repository acceptance needs separate regression cases. | T00 and T07 explicitly cover same-name project creation. T06 and T07 cover an external edit after approval, a blocked build and approval of a new revision before building the edit. |

The [dependency and Git feasibility audit](evidence/2026-11-21-repository-audit.md) passed for eight tasks, eight workspace criteria, and five earlier review findings. The reviewed plan has no open blocking findings. The Creator migration, failed-commit recovery, browser workflow and end-to-end build remain implementation acceptance work.
