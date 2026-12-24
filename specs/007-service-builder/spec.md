# Service Builder

Status: KI service catalog and lifecycle support for locally generated services is implemented. Visual service workflows and service specs are implemented under [Workflow Canvas and Definition Specs](../008-visual-workflows/spec.md). Storylight is a separately declared built-in adapter and was not used for workflow validation.

## Purpose and service model

KI must distinguish **project discovery**, **service registration**, and **service execution**. Creating or editing a project in OpenCode, VS Code, Xcode, or another tool does not register it with KI. KI does not infer a safe launch command by scanning arbitrary folders. A service appears in KI only when it is declared as a built-in adapter or explicitly promoted/registered by the operator.

Every registered service has a stable ID, display name, source/workspace, launch recipe, bind address and port, readiness contract, dependencies, lifecycle policy and ownership. Service definitions remain visible while stopped. Runtime state is separate from definition state: registered/stopped, starting, ready, unhealthy, failed, conflict, or unavailable. Observe existing listeners before a start. Taking over an existing listener requires a separate explicit action.

Service Builder is a KI tool and UI for creating service definitions. A generated service is not a KI service while it is a draft or candidate. Operator promotion registers a verified, versioned definition, assigns its KI-owned workspace, and makes it visible in Services. After promotion, KI can start, inspect, stop, and restart it through the managed lifecycle adapter. Rollback selects an earlier registered version. Promotion never runs the service automatically.

Each service definition also has a structured service spec and an executable operator workflow graph. The graph is run as a queued job and may use tools, models, services and conditions with explicit permissions. It does not replace the service process lifecycle adapter.

For the [independent service architecture](../004-hub/spec.md#target-architecture-for-independent-services), Service Builder produces or imports the same versioned registration contract for new and existing applications. Review the supervisor, launch recipe, health check, persistent data location, permissions, and supported lifecycle actions in the candidate. Validate KI reconnection, data continuity, and failed activation rollback with a disposable instance. Publish a checked registration separately from activating it. An existing standalone app can keep its checkout and implementation when its adapter meets the contract.

Built-in adapters such as llama.cpp and Storylight use explicit, version-controlled service declarations; they do not require generation through Service Builder. Storylight being present in the repository or being created by an external coding agent is insufficient by itself. Its KI adapter must be registered, and its service row must be rendered from the service catalog. Source discovery may suggest a project for registration, but must not launch it or grant access automatically.

## Acceptance criteria

| ID | Acceptance |
| --- | --- |
| SB-01 | For the first supported contract, the operator supplies an ID, purpose, and requested unprivileged port. The interface is the standard loopback HTTP service contract with GET /health; dependencies are empty and lifecycle is operator-controlled. Preflight inventories registered service/tool IDs and live listeners before generation. |
| SB-02 | A repeated ID, reserved ID or occupied port is rejected with a useful explanation. Generation and registration never stop or take over an existing process. |
| SB-03 | A candidate envelope records source, API contract, plan and checks. Its manifest records ID, requested port, loopback bind, readiness path, empty dependencies, capabilities, permissions, runtime, launch command and SIGTERM shutdown. Promotion assigns a new KI-owned versioned workspace. |
| SB-04 | Candidates are generated in isolated workspaces and can only be started in isolated check mode before promotion. Static validation enforces the initial local Python service contract. |
| SB-05 | Isolated checks present evidence for readiness, competing-start port rejection, graceful shutdown and restart. A readiness timeout fails the check and blocks promotion. Dependency checks are deferred because the first contract requires no dependencies. |
| SB-06 | Explicit promotion registers a new definition version and launch recipe in KI without starting it. It becomes visible as stopped in Services. A duplicate promotion does not overwrite prior versions. |
| SB-07 | Registered generated services have stable detail URLs and managed start/stop/restart controls. Start rechecks port conflicts and readiness; external listeners remain conflicts. Generated-service takeover is not yet supported. |
| SB-08 | The Services index lists all built-in and promoted services, including stopped services. Each detail view identifies ownership, configured port, observed listener and current status. Generic app-process detection is not treated as service registration. |
| SB-09 | A built-in adapter can be registered and displayed without probing it during build/install. Its existing readiness and lifecycle adapter remains separate from generated-service lifecycle. |
| SB-10 | A harmless synthetic service can be checked, promoted, displayed while stopped, started, stopped and restarted. Repeat operations preserve version history and do not create duplicate definitions. |
| SB-11 | Service Builder edits the service spec and workflow graph, shows generated Markdown, and persists both into the promoted service version. The service detail view can run its operator workflow. |

## Safety and operations

Service Builder does not automatically grant network or filesystem permissions from a model proposal. The operator chooses permissions, and candidate checks run in a KI-owned workspace with a restricted environment. Default bind is loopback. KI workloads do not prevent system sleep. Service discovery is read-only; service registration and external-process takeover are explicit actions.

Storylight uses a built-in adapter because KI already has a dedicated server lifecycle implementation. Its row consumes that adapter's state and controls. Later Storylight work may reconcile its actual launch command, configured port, data paths, and Ollama/ComfyUI dependencies. Do not test the adapter against Storylight until that work is explicitly resumed.

First-iteration limits: existing arbitrary project folders cannot yet be adopted through a generic registration form. They need a built-in adapter or a generated, checked, promoted service definition. Generated services are restricted to the standard-library Python HTTP contract with no dependencies. Crash recovery after KI is forcibly killed is surfaced as an external port conflict; KI does not silently take ownership. Broader dependency contracts, generated service editing, and external-process takeover remain future work.

## Build sequence

1. Define service identity, metadata, lifecycle adapter, ownership and readiness contracts.
2. Implement service catalog listing and detail views for built-ins and promoted definitions.
3. Implement isolated candidate generation, conflict checks and evidence review.
4. Promote verified candidates into versioned definitions and KI-owned workspaces.
5. Implement managed lifecycle actions for promoted Python services and retain separate built-in adapters.
6. Verify against a synthetic service. Storylight validation is a separate, later task.
