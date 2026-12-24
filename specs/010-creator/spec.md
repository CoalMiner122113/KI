# Creator

Creator is a built-in KI service at **Services → Creator**. It uses KI's local inference queue. Each project stores its conversation, proposed specs, saved revision links, task plans, approvals, and delivery evidence in the local catalog.

## Models by stage

- In **Creator → Models**, choose a registered local model and requested context size for **Spec discussion and revision**, **Task planning**, **Plan QA**, and **Coding and build**. A stage can also use the active KI model. On this Mac, use Flash Next for spec work and Qwen3 Coder Next with a 32,768-token context for planning, QA, and coding.
- The approved creation cycle captures its stage assignments, and queued generated builds retain the selected model. Creator-linked OpenCode **Build** turns select the current Coding and build assignment. Ordinary OpenCode turns use the active KI model.
- KI loads a different assigned model when the stage reaches the front of the single inference queue. Wait for ongoing requests, verify the requested model and context before sending the prompt, and report a load failure. An externally managed listener requires the operator to select the requested model and context in that runtime.
- Record the observed model and context for spec, task, and QA calls with the project or revision, and with the generation attempt for automated builds. Show the model used in Creator. For a stage that runs without inference, use its existing deterministic check evidence.

| ID | Acceptance |
| --- | --- |
| CR-MODEL-01 | Assign different models to spec and coding, reload Creator, and confirm the assignments and token counts persist. |
| CR-MODEL-02 | Queue an assigned stage behind active inference. Verify the loaded model switches only after the existing request completes and the prompt uses the observed model and context. |
| CR-MODEL-03 | Inspect model attribution on a Creator stage and an automated build attempt. Change the settings and confirm they apply to new work while an approved cycle retains its selections. |

## Project approval

New projects follow the [project approval spec](../013-creator-project-flow/spec.md). One review authorizes the project and its planned artifacts. The artifact-level cycle below remains the implementation worker and an inspection view for older workspaces.

## Legacy project workspace

The project opens at its spec directory. Tools, services and proposals use separate groups. A saved spec opens in the project reader with purpose, acceptance criteria, contracts, permissions and failure modes in a consistent order. Earlier revisions open as read-only specs in the same reader. Task plans and delivery evidence appear with the current spec.

The conversation stays alongside the reader on wide screens. Selecting a current revision scopes discussion and refinement to that spec. The composer keeps unsent text when navigating between specs. Sending a message shows it immediately, then reports when it is queued or generating. Creator previews the reply as the model emits it. The complete model response is still validated before proposals enter the directory.

## Legacy project flow

1. Describe the desired outcome in Creator. The agent can ask clarifying questions, propose structured tool or service specs, discuss existing specs, or propose a refinement of one selected spec. Operators can also add tool and service specs by hand.
2. Review and edit the proposed requirements, then save an immutable revision using the shared builder contract. The project preserves earlier revision links.
3. Generate a task plan from the current saved revision. Show task work and the anticipated check for each task. Approving a specific plan binds the approval to that plan and revision.
4. Run model QA on the approved task plan. A failed review returns notes and requires a new plan and approval. A passing review queues the appropriate KI builder. Builder input includes the approved task plan and spec.
5. Import the output as a draft or candidate. Run the exact tool example fixture or the isolated service lifecycle checks. Report failures with links to the run and the candidate where available. Creator can retry or check an operator-corrected candidate from the same plan.
6. Present the checked candidate, evidence, and any manual acceptance criteria. Publication is an explicit operator action and checks that the draft or candidate still matches the checked implementation. Published services appear stopped in KI.

## Initial implementation scope

A project can have multiple specs. An approval runs one spec through the pipeline. Creator's implementation scope follows the existing KI builders: new Python tools and new standard-library Python loopback services. Project-wide dependency scheduling and updates to already-published catalog IDs are outside this first implementation. Tool example checks and service lifecycle checks are automated. Custom acceptance criteria remain available for operator review. OpenCode remains available through the separate Create Service flow.

## Operator API

GET /api/v1/creator/projects lists projects. GET /api/v1/creator/projects/:id returns a project workspace. The POST actions under /api/v1/creator support create, chat, add-spec, save-spec, task, approve, retry, and publish. The operator credential is required.

## Creator workspace

**Status:** The project workspace is available. The automated creation cycle and live map below define the next revision of Creator. The legacy workflow above and the reliability spec describe the existing implementation and its migration baseline.

### Workspace layout

- Open Creator from KI Services in a separate browser tab. The Creator tab has its own project workspace with a spec tree, document reader and editor, and an agent conversation. Use OpenCode's workspace layout as inspiration and give Creator its own visual identity.
- The spec tree is scoped to the selected project. Put the project brief first, then group artifact specs and proposals. Expand a spec to navigate to its Markdown, prototype, and revision history. Selecting an entry changes the document while preserving the conversation, composer draft, and stage.
- The project brief records the agreed outcome, scope, decisions, dependencies, and open questions. The agent uses the saved brief when discussing the project or drafting a new spec. Chat is scoped to the project by default and can explicitly reference the selected spec and revision.
- Make the live creation map the primary way to inspect progress. Selecting a stage opens its evidence and history. Open the current spec review from the map when Creator needs a decision. Stage links and the existing spec reader remain addressable. Browsing a stage has no side effects.

### Project folders and version control

Creator provisions one local Git repository per new project under the user-owned project root, which defaults to `~/Developer/KI Projects/`. Show the proposed location on creation and the actual location in the project workspace. Derive a filesystem-safe slug from the project name and resolve collisions without reusing another project's folder. The location stays stable when the display name changes.

```text
<project-slug>/
  specs/          Project brief, Markdown specs, task plans and Mermaid source
  prototypes/     Versioned UI previews and synthetic examples
  src/            Tool and service implementation
  tests/          Acceptance checks and synthetic fixtures
```

- Creator's default tree shows project documents and prototypes. Source files live alongside them in the repository and are available through **Open in OpenCode**. OpenCode opens the same project checkout. The Build view can link to implementation diffs without adding source files to the spec tree.
- Initialize Git locally. Record commits at explicit spec approval and reviewed implementation checkpoints. Stage only the files belonging to the checkpoint. A competing edit or a failed commit must be visible and must not mark the checkpoint complete. Remote setup and pushes are optional user actions.
- Use the configured Git identity for commits. If none is configured, **Set Git author** in the project brief saves an identity for just that repository.
- The repository holds editable documents, source, and shareable fixtures. KI retains immutable spec, prototype, and plan revisions, approvals and build receipts in its catalog. Record the relevant Git commit for each checkpoint. An externally edited file enters the workflow as a new revision when imported or saved in Creator. Changes to approved files require a new approval before building those changes.
- Keep private conversations, secrets, credentials, production inputs, and runtime data outside the Git repository. Keep candidate execution and installed workloads in KI-managed workspaces. Publish only the checked candidate through KI's existing publication flow.
- Under the [independent service architecture](../004-hub/spec.md#target-architecture-for-independent-services), Creator runs under its own supervisor and owns project and build state. Creator uses KI's authenticated API to pin dependencies, register checked releases, and request authorized lifecycle operations. Creator records resumable build checkpoints so a hub restart cannot duplicate a publication or a side effect. The current Creator runtime is served by KI.
- Existing Creator projects keep their current data and history. Provision their repository on an explicit migration action rather than silently moving data.

### Automated creation cycle

Creator takes responsibility for drafting, validating, tasking, QA, building, checking, and delivering the requested solution. The operator describes the desired outcome and reviews the spec whenever Creator needs authorization for a new or materially changed outcome. Task plans, QA findings, candidates, checks, and delivery records remain visible for inspection.

#### Spec review and authorization

- Record the requested outcome in the operator’s terms. Include the artifact or service scope, real-world effects, required integrations, concrete success evidence, and any unresolved decisions. Keep a synthetic example for offline checks. If the request is to create real events, a synthetic tool can be a partial deliverable with its own status.
- Creator drafts the spec, build contract, acceptance checks, dependency proposal, and prototype if applicable. It validates the draft and repairs routine omissions before asking for review. When a decision materially affects the outcome or the side effects, put the question and options in that same review. Collect related decisions together.
- Show missing prerequisites before offering approval. A real Calendar write needs an integration criterion, a designated test event, and an exact published bridge version that advertises the Calendar protocol. If the bridge is missing, show the run as blocked and preserve its earlier review history.
- The normal review offers **Approve spec and continue** and **Request changes**. Approval binds the exact spec revision, build contract, fixtures, integration scope, prototype, acceptance criteria, dependency pins, and delivery scope. Show any live test writes and catalog publication covered by the approval. If an approved dependency is itself being created under the same review, record its artifact ID and resolve the planned output to an exact version before the dependent build runs.
- Approving the spec starts the authorized creation run. Creator handles task drafting, task plan QA, builds, candidate imports, isolated checks, permitted integration checks, and publication to the local catalog when publication is in scope and required evidence has passed. A task plan, source diff, QA report, or successful demo has an inspectable link without a required approval click of its own.
- Return to spec review if a repair changes requested behavior, the contract, acceptance criteria, fixtures, prototype, permission or side-effect scope, external destination, dependency pin, or delivery scope. Show the exact proposed change and the failed check or decision that caused it. Routine task reordering, implementation repairs, and rerun of an unchanged approved fixture stay within the existing approval.
- Keep macOS permission prompts and explicit invocation of a real tool distinct from Creator’s review workflow. An approved test may run only against its stated target and bounds. If permissions are unavailable or the next test would exceed those bounds, stop at the blocker and show the required decision. Leave service deployment, installation, and takeovers to their existing operator controls.

#### Gates and loops

| Stage | Creator’s responsibility | Transition |
| --- | --- | --- |
| Draft and validate | Capture the intent, assemble the spec and contract, check required inputs, and identify real integrations and proof. | Repair invalid draft details internally. Ask for a decision in spec review when intent or authority is uncertain. |
| Spec review | Present the outcome, acceptance evidence, dependency choices, and authorized effects in one review. | Approval records a revision and starts Task. A change request returns to Draft and validate with the review notes. |
| Task and plan QA | Generate a plan, map tasks to criteria, verify feasibility and available capabilities, and fix plan findings. | QA findings that fit the approved scope loop back to Task. A material change goes to Spec review. A passing plan starts Build. |
| Build and isolated checks | Generate or repair a staged candidate. Run deterministic source and contract validation plus the approved synthetic fixture or lifecycle checks. Capture results for every attempt. | Repairable failures loop back to Build. A scope change goes to Spec review. Exhausted retries show a blocker. Passing checks lead to the required integration or evidence gate. |
| Integration and delivery | Verify the requested behavior with the authorized integration evidence. Record the checked implementation and exact dependency versions. Publish if the approved scope includes publication. | Missing required evidence keeps the result blocked or partial. Passing required evidence produces a delivery receipt. |

- Retain each task plan, QA outcome, and candidate attempt. Bind each attempt to the approved spec and the plan revision that produced it. Before importing, checking, or delivering a candidate, recheck the approval and candidate identity. Save a new Git checkpoint for the checked implementation.
- Bound automatic retries by stage. Persist the phase, attempt number, prior failure, and next permitted action. Stop on a repeated failure or when the budget is exhausted, and explain the blocker in plain language. Resume from the latest durable checkpoint. Restarting KI or reconnecting to Creator must preserve the run and prevent duplicate external writes and deliveries.
- Record an idempotency key and outcome for each authorized live check and publication. If Creator loses contact after submitting a write, reconcile that operation against the existing receipt or integration before attempting another one. A write with an unresolved outcome remains blocked for inspection.
- Deliver a summary with the checked revision, usable entry point, and evidence for each required criterion. Preserve a partial candidate if the user can learn from it. State exactly which requested behavior remains unverified and why.

#### Live creation map

Display the following state graph for the selected creation run. The runtime map uses saved transition events from KI. A static Mermaid diagram in a spec is a reference, while the workspace map reflects the actual run.

```mermaid
flowchart LR
    D[Draft and validate] --> R[Spec review]
    D -->|Repair draft| D
    R -->|Request changes| D
    R -->|Approve| T[Task plan]
    T --> Q[Plan QA]
    Q -->|Repair plan| T
    Q -->|Pass| B[Build candidate]
    B --> C[Isolated checks]
    C -->|Repair implementation| B
    C -->|Pass| I[Integration and evidence]
    I -->|Pass| V[Deliver]
    Q -->|Material change| R
    C -->|Material change| R
    I -->|New scope or effects| R
    Q -->|Retries exhausted| X[Blocked or partial]
    C -->|Retries exhausted| X
    I -->|Required access or evidence missing| X
```

- Give each node a status labeled queued, running, passed, waiting for review, blocked, partial, delivered, or skipped with a reason. Mark the active node and show when it changed. Use text and accessible state alongside any color or animation.
- Show direction, the last transition reason, and an iteration count on loops. Clicking a node reveals the relevant spec revision, plan or candidate attempt, checks, diagnostics, and next action. Keep prior attempts visible after a loop so an agent or user can see what changed. On small screens, provide a compact chronological rendering of the same graph and transition history.
- Keep routine transitions out of the operator’s way. Raise a review notification when an operator decision is needed, a concise blocker when authorized progress stops, and a delivery notification when the approved result is ready. The map continues updating while the user reads or chats elsewhere. On reconnect it restores the last persisted state and then receives new events.
- Each persisted transition identifies the run, node, attempt, from and to states, reason, timestamp, approved revision, and evidence references. The displayed graph, detail views, and agent context come from this history so they report the same state.

#### Real integration reference case

For “Create a real Apple Calendar event to test,” the approved outcome must include a usable tool with a real Calendar integration. Creator discovers an existing capable bridge and pins it, or proposes the bridge and tool together for the same spec review. Mock events, offline fixtures, and passing syntax or schema checks count as earlier evidence. Completion requires proof of an actual event through the approved bridge in the designated test calendar, including the destination and returned identifier. Where the authorized permissions support it, verify the event fields against the approved payload. A missing bridge, unavailable access, or missing required proof leaves the run blocked or partial. A fixture-only artifact can be delivered as the final result if the user approves a revised spec with that outcome.

The live map interaction is illustrated by the [creation-cycle prototype](prototypes/creation-cycle.json), in the Creator prototype format.

### Markdown, diagrams and prototypes

- Start each requirements document with the outcome and a concrete example. Follow with scope, user flows, dependencies, acceptance criteria with stable IDs, open questions, and build details when known. Render readable Markdown with headings, lists, tables, callouts and examples. Keep Markdown source available for editing and export.
- Store the Markdown and any structured builder inputs against the same immutable spec revision. An incomplete or unsupported JSON contract keeps the Markdown available as a requirements draft. Show the build contract in the initial editor and require it to validate before spec approval, tasking, or plan QA.
- Use fenced Mermaid when it clarifies system boundaries, data flows or a state machine. Render diagrams locally and retain their source. An invalid diagram displays readable source and an error within that block while the rest of the document remains usable.
- Every spec includes a prototype review step. For a UI change, attach a clickable prototype that covers the main path and at least one meaningful empty, error or blocked state. For a service or tool without a UI, use an interaction example or record why a UI prototype does not apply. Link prototype screens or scenarios to acceptance criteria.
- The reader opens a prototype preview alongside its originating spec. Version prototype assets with the spec and include their version in approval. Preview executable prototypes in isolation with synthetic inputs and without KI credentials or production data.

### Acceptance criteria

| ID | Observable result |
| --- | --- |
| CR-UI-01 | Launch Creator from Services. One new tab opens at the requested project. The user can follow a direct link to a spec and retain the project when switching stages. |
| CR-UI-02 | Open the brief, two specs and a previous revision from the tree. Chat remains available and the unsent composer text survives each navigation. |
| CR-UI-03 | Save a requirements draft with an open contract decision. The document renders and shows which build input is missing. Approve spec and continue becomes available after the saved contract validates. Tasking and QA also reject older incomplete revisions and link back to the contract editor. |
| CR-UI-04 | Review a valid Mermaid diagram, an invalid one, and a clickable UI prototype from the same spec. The document remains usable and the prototype preview has no access to KI credentials. |
| CR-UI-05 | Approve the spec and then change the requested behavior, build contract, fixture, or prototype. Creator displays the stale approval and requires another spec review. An internal task plan repair within that spec proceeds automatically. |
| CR-UI-06 | Check a candidate with a passing lifecycle check and a pending behavior criterion. The map and evidence show both. Creator withholds delivery for the approved outcome until the criterion is met or the user reviews a spec that changes the criterion. |
| CR-UI-07 | Create two projects with colliding names under the configured project root. Each has a distinct local Git repository with the standard layout. Component specs are visible when the library opens. Select a component refinement and verify that Open in OpenCode uses its owning checkout and retains the selected revision. |
| CR-UI-08 | Approve a spec, edit it externally, and attempt to build that edit under the earlier approval. Creator requires a new revision and approval. A reviewed implementation records its Git commit and checked candidate, while unrelated local edits, conversation data, credentials, and runtime data stay out of the commit. |

### Automated cycle acceptance criteria

| ID | Observable result |
| --- | --- |
| CR-CYCLE-01 | Give Creator an implementable tool request, approve one reviewed spec, and reach delivery without clicking through task drafting, plan approval, plan QA, build, fixture checks, or local catalog publication covered by that approval. |
| CR-CYCLE-02 | Inject a repairable plan error and then a candidate failure. The map shows Task → Plan QA → Task and Build → Isolated checks → Build, with attempt counts, reasons, and retained evidence. The existing approval stays current. |
| CR-CYCLE-03 | Cause a fix to require a different schema, dependency, or permission. The map returns to Spec review with the material diff. No build or integration step uses the changed scope until approval. |
| CR-CYCLE-04 | Restart Creator during an active run and reopen it on a second view. Both views show the same persisted stage and attempt history. The run resumes safely and neither a prior live test write nor a delivery is duplicated. |
| CR-CYCLE-05 | Ask for a real Calendar event creation tool. A passing synthetic fixture alone leaves integration evidence pending. Under the reviewed integration scope, an event is created in the designated test calendar and the receipt supplies its actual identifier and destination. Removing access yields a blocked or partial result. |
| CR-CYCLE-06 | Exhaust the retry budget with a repeated failure. Show one blocker with the failed stage, last diagnostic, and available operator decision. Preserve the candidate and prior attempt history. |
| CR-CYCLE-07 | Inspect the map with keyboard navigation and on a narrow viewport. The active phase, loops, blocked state, and evidence links remain understandable without color or animation. |

### KI Catalog and refinements

- The catalog lists published tools, generated services, and built-in services. Open any published version to read its spec, locate the owning checkout, see known consumers, or select it for a project. A project's catalog dependency is an explicit version pin. Apply project pins to a spec through its dependency editor. Existing published workflows retain their own explicit pins.
- Keep an existing dedicated Git checkout. Initialize an owned checkout on first refinement when needed under `~/Developer/KI Projects/Artifacts/tools/<id>` or `Artifacts/services/<id>`, using the configured project root. Keep the project repo and previous spec revisions. Storylight uses its dedicated checkout. KI and Creator use their installer source checkout.
- Refinements use the same automated creation cycle. Spec approval records the base release and checked-in spec. Each task and build attempt records its plan revision. Build verifies the edited implementation or runtime configuration in the artifact checkout. Deliver the checked candidate under the same ID according to the approved publication scope. If a newer base was published, open a new spec revision from that base and approve it before checking or publishing.
- Service publication creates a staged version. Deployment is an explicit action that checks the listener, checks readiness of the selected release, and restores the prior release after failed activation. A pinned service dependency requires the selected revision to be running. Storylight takes a snapshot of the reviewed commit and continues to use its existing projects directory. llama.cpp and OpenCode start their installed binaries with reviewed settings. KI and Creator runtime installation uses `ki_ctl.py install`.
- Verify pin persistence across projects, stale publication rejection and checkout preservation, port conflicts and readiness rollback, and built-in catalog/refinement behavior. Use synthetic services and a synthetic Storylight checkout for these checks.

### Project and catalog navigation

Use the [KI taxonomy](../004-hub/taxonomy.md) for user-facing labels and agent classification. The project spec owns the outcome and end-to-end acceptance. Component specs describe the tools and services this project will deliver or refine. Published versions the project reuses appear under pinned dependencies.

Use [project and artifact versioning](../014-project-versioning/spec.md) to record a project Git checkpoint separately from component publication. The Versions page lists published components and the latest project checkpoint. It distinguishes the project Git commit from any verified source commits for those releases.

Projects and KI Catalog are peer destinations in Creator's header. Projects collect the brief, specs, prototypes, tasks, and QA for a body of work. Inside a project, **Project specs** holds its editable documents and their revision history. **Dependencies** lists the project's pinned published versions, grouped into Tools and Services, along with references recorded in individual specs.

KI Catalog organizes reusable published artifacts into browsable **Tools** and **Services** groups. An artifact detail shows its identity, published spec, versions, checkout, and consumers. Project consumers link back to their dependency view. Users can select a project when adding or refining an artifact from the catalog.

A project dependency opens the exact version it pins. A newer release adds an **Update available** link to review that release. Browsing it leaves the pin in place. Changing the pin is an explicit action with a confirmation showing the old and new versions.

```mermaid
flowchart LR
    P[Projects] --> S[Project specs]
    P --> D[Dependencies]
    C[KI Catalog] --> T[Tools]
    C --> V[Services]
    T --> A[Artifact and published versions]
    V --> A
    D -->|Open pinned version| A
    A -->|Used by| D
```

| ID | Observable result |
| --- | --- |
| CR-NAV-01 | Open Projects and KI Catalog from the header. Browse Tools and Services as separate groups and open an artifact version by direct link. |
| CR-NAV-02 | Open a project and find editable documents under Project specs. Open Dependencies to see pins and spec references, or an empty state with a link to the catalog. |
| CR-NAV-03 | Open a dependency pinned to v1 while v2 exists. The detail opens v1, shows an update link, and leaves the pin at v1 until a version change is confirmed. |
| CR-NAV-04 | Follow a project consumer from an artifact's Used by section to that project's Dependencies view. |

### Agent context

Creator chat and OpenCode in KI share a bundled guide to projects, catalog pins, Tool Builder, Service Builder, spec review, QA, and deployment. New Creator project checkouts receive the guide as `AGENTS.md` so coding agents can find it from the checkout.

Opening OpenCode from Creator carries the project and, when selected, the current spec revision. KI validates that scope against the checkout and supplies the agent with the project and artifact identity, relevant spec paths, stage, base version, and pinned dependencies. The OpenCode view displays the recognized scope. KI resolves this metadata on each chat turn so later changes to the project can be reflected. An unrelated checkout receives no Creator project metadata.

### Drafting a project brief in chat

A request to draft or revise a project brief produces a reviewable project document. Creator links the proposal from the chat reply and from Project brief. The draft opens with a Markdown preview and can be edited before saving. Saving updates the brief in the project checkout and creates a new brief revision. If someone saves another version first, Creator requires a fresh proposal against that revision. Tool and service proposals continue through their own spec review.

### Build contract verification in Creator and OpenCode

A selected spec can receive a build contract proposal from Creator chat. Validate the proposal with the same rules used for tasking and show actionable feedback in the editor. Bind the proposal to the selected revision and require an explicit save for it to become a new spec revision. The editor can also verify unsaved contract JSON directly. Send a read-only validator command with the selected spec's OpenCode context. Contract validation covers input structure and example data, with implementation and acceptance checks handled by the normal QA and Build stages.

### Build failure diagnostics

Show the failing stage, a readable explanation, and the next check on Build and the associated run. Keep machine-readable diagnostics available in the run API and the revision-scoped Creator chat and OpenCode context. Include a source location or subprocess exit status when the worker observed one. Keep private payloads, full child output, and generated source out of persisted diagnostic records. For older runs, show the original recorded error and identify the missing details.

## iPhone review

[Creator Companion](../024-creator-companion/spec.md) reads active projects and renders their Markdown and Mermaid on iPhone. Suggestions and feedback appear under **iPhone feedback** beside the project conversation, with the reviewed revision when one was selected. The Mac operator reviews each note and decides how to use it.
