# KI project and artifact taxonomy

A **project** is a body of work with an outcome and a spec. It can deliver new services or tools, refine existing ones, or assemble versions already in KI Catalog. A **service** and a **tool** are both catalog artifacts. Several projects can use the same artifact.

| Term | What it represents | What Creator records |
| --- | --- | --- |
| Project | The outcome, requirements, and work needed to deliver it. | Project brief and spec, planned artifacts, reused versions, acceptance criteria, and delivery evidence. The project has a checkout. Lifecycle controls belong to its executable artifacts. |
| Service | An application, server, or worker process with a lifecycle and a readiness or health contract. It can provide a UI, API, inference, or access to a host capability. | Service ID and release, endpoint or worker interface, runtime, health, configuration and data locations, dependencies, and lifecycle actions. KI observes the service and can control it through a verified adapter. |
| Tool | A bounded, callable operation that accepts structured input and returns a structured result or receipt. It may call a service and may take time to finish. | Tool ID and version, input and output contracts, permissions, dependencies, synthetic fixture, and per-invocation evidence. Its execution controls apply to individual runs. |
| iOS app | A native iPhone client with its own build and installation lifecycle. | App ID and version, owning project, source commit, approved spec, required KI releases, and individual build and device QA results. Xcode manages signing and installation. |

## Decide what to build

1. Start with the user outcome. Put requirements that span components and end-to-end acceptance in the project spec.
2. Check KI Catalog for capabilities that already satisfy the requirement. Reuse a published version by kind, ID, and version. Refine a published artifact under its existing ID when its contract or behavior needs to change.
3. Plan a service when something must be installed, supervised, or health-checked as a persistent process. Plan a tool when consumers need a callable operation with a useful contract and a result or receipt. A browser form, HTTP endpoint, or internal function can stay part of a service when it serves only that application.
4. Where an operation requires a persistent runtime, give the callable operation and runtime their own contracts. A tool can request event creation and return a receipt while a bridge service owns macOS Calendar access and health.
5. A workflow orchestrates steps inside a tool or alongside a service. A skill gives an agent instructions. A schedule records when to execute a supported target. A run records one attempt. Classify each of these by its role.

## Ownership and reuse

- Creator shows **Project spec** for the outcome and acceptance. It shows planned or refined component specs by artifact kind. **Pinned versions** shows published dependencies and their exact versions. Identify which capabilities this project delivers and which it reuses.
- KI Catalog records published artifact identities. An artifact has one canonical source checkout. A project can share that checkout with its first artifact or reference a dedicated artifact checkout. Classify artifacts by their contracts and runtime roles regardless of Git layout.
- Each artifact declares its immediate dependencies. A component spec can reference another planned artifact from the same project. Creator resolves that reference to the exact published version before building the dependent component. Published consumers retain their pins until explicitly upgraded.
- A [project checkpoint](../014-project-versioning/spec.md) records the spec and resolved component and dependency versions. Services and tools have their own catalog releases. A project and its primary service can share one checkout. Reusable tools keep their own release history in canonical tool checkouts.
- Creator’s automated build cycle currently requires a planned component. For an outcome covered by published versions, pin the releases and record acceptance in the project spec.

## Examples

| Project | Services | Tools |
| --- | --- | --- |
| Wishlist | Wishlist serves the browser UI and API and manages its SQLite data. | V1 keeps item editing as an application action. A reusable item-creation tool can be specified when another project or agent needs its own callable contract. |
| Calendar event creation | The macOS Apple Calendar bridge owns the running adapter and host permission. | The Calendar event creation tool takes event details, invokes the pinned bridge, and returns a receipt. |
| Storylight | The Storylight server provides the audiobook studio and project runtime. | Published extraction and summarization operations can be reused by other projects at their pinned versions. |
| Creator | Creator is a project-building service. Today its runtime shares KI’s process. | Tool Builder and Service Builder are callable build tools. Creator uses their contracts and evidence to deliver project artifacts. |

## Review checks

- A Wishlist spec can deliver one service and zero tools. Its UI actions remain in its service spec.
- A Calendar project shows the bridge as a service and event creation as a tool with a service dependency. Tool run results and service health are inspectable separately.
- Two projects can pin the same published tool without copying its source. Publishing a newer version leaves both pins intact.

## Change specs and Git owners

A change has one initiating project, stable ID and canonical Git document. A change can target multiple components in different repositories. The registry resolves each component to its source paths and Git owner. See the [change spec requirements](../026-spec-driven-ki/spec.md) and [relocation procedure](../026-spec-driven-ki/relocation.md).
