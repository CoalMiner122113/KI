# Workflow Canvas and Definition Specs

Status: implemented in the local KI workspace. Synthetic tool-graph coverage was exercised; Storylight was not used for workflow validation.

## Intent

Tool Builder and Service Builder share a ComfyUI-inspired visual data-flow canvas and a versioned structured definition spec. The canvas is an executable directed acyclic graph (DAG), not a screenshot or decorative diagram. The structured spec is the source of truth; KI derives readable Markdown from it and stores both with each definition version.

Tool workflows define how an invocation transforms its input into its output. Service workflows define repeatable operator workflows associated with a registered service, such as checking its health, using a model or tool, branching on a result, and returning a structured result. Service lifecycle remains a separate managed concern: the service adapter starts, waits for readiness, stops and restarts the process. A workflow can request those operations through explicit service nodes and permissions.

## Definition spec

Every tool and service definition has a versioned spec with:

- Name and purpose.
- Input and output contracts using KI's supported JSON Schema subset.
- Side effects.
- Explicit permissions, including model inference, tool invocation, or service actions used by workflows.
- Failure modes and acceptance criteria.
- Generated Markdown view for reading, copying, and reviewing.

Tool specs travel in drafts, runs, and published versions. Service specs travel in candidates and promoted service versions. Promotion requires a purpose; definitions remain editable until promotion, and edits to a promoted version create a new version. Markdown is derived from the structured fields and stored with each version.

## Graph contract

Workflow schema version 1 contains positioned nodes and directed edges. Each graph has exactly one `input` and one `output` node. Supported executable nodes are `tool`, `model`, `service`, and `condition`. Connections are directed, acyclic and carry data. A model node calls a selected local model. A tool node invokes a published KI tool version. A service node invokes a declared service adapter action. A condition node evaluates a typed comparison and selects `true` or `false` outgoing edges. Input and output nodes are structural.

Node configuration is JSON. Data references use `{"$ref":"input.path"}`, `{"$ref":"nodes.node_id"}`, or `{"$ref":"upstream"}`; strings may interpolate references with `{{input.path}}`. One incoming connection supplies that value directly; multiple active connections supply an object keyed by source node ID. An output node returns its configured value or its upstream value by default. Nodes with no active incoming edges are skipped after branch evaluation.

Graphs run in topological order and preserve input/output schema validation. Cycles, unreachable nodes, duplicate IDs, missing references, unknown node types, unavailable tool versions, undeclared service actions and missing permissions fail validation or execution with a node-specific error. Workflow execution never evaluates arbitrary source code. The graph UI supports moving nodes, adding/removing nodes, connecting ports, selecting condition edge labels, editing node JSON, saving and running.

## Permissions and safety

Workflow permissions are explicit and versioned with the definition. `model:infer` grants model-node inference. `tool:<id>:run` grants a tool node permission. `service:<id>:<action>` grants a service node permission for that action. A workflow with missing permission fails before invoking that node. Service start/stop/restart operations still use the registered adapter's ownership, conflict, and readiness checks. No shell or arbitrary Python nodes are supported in schema version 1.

## Acceptance criteria

| ID | Acceptance |
| --- | --- |
| WF-01 | Tool and Service Builders collect structured specs and show Markdown generated from the same values. Specs persist in candidate/draft and published versions. |
| WF-02 | Both builders provide a graph canvas with positioned nodes, drag, add/remove, input/output ports, directed edges and true/false condition branches. |
| WF-03 | A tool can save, test and promote a workflow-mode graph. A service candidate can save and validate its graph, then promote it with its spec and workflow. |
| WF-04 | Direct workflow runs execute tool, model, service and condition nodes, preserving queue behavior for model calls and schema validation at boundaries. |
| WF-05 | Missing workflow permissions, cycles, unreachable nodes and unknown references fail with actionable errors and do not execute partial unsafe operations. |
| WF-06 | A promoted service exposes its workflow on the service detail and can run it through KI's queue. Its process lifecycle controls remain separate. |
| WF-07 | Legacy code tools continue to work in code mode and receive a migration-safe default spec/workflow. |
| WF-08 | A synthetic workflow passes data through a tool, local model stub and condition branch, returns the expected output, and records version, result and failure details. |

## Implementation notes

The canvas is integrated into the existing tool workspace, service candidate review and managed service detail pages. Service workflow edits create a new stopped service version after checking the expected active version and ensuring the service is stopped. Tool graph runs use KI's run queue; service workflow runs use their promoted service version in the same queue. Generated service status lookup is isolated from built-in adapters. The UI uses JSON node configuration for the first iteration, and the graph runner is sequential.

The first synthetic tool graph covered a published sum tool, a local model stub and a condition branch. Python compilation and whitespace checks passed. Browser rendering has not been verified. No Storylight integration or runtime test was performed.

## Initial exclusions

Workflow schema version 1 has no loops, parallel fan-out execution, remote workers, shell nodes, arbitrary Python nodes, automatic project-folder registration, or cross-run event triggers. Graph execution is sequential and deterministic. Service workflows are operator-run jobs; they do not replace service lifecycle adapters. Broader workflow scheduling and visual run tracing can follow after this baseline.
