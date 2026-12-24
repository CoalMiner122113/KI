# KI hub requirements

Status: first pass implemented on the target Mac. See [verification and open checks](review.md). This spec governs the shared Mac service, local browser, and client contract. The local inference baseline is evidence for an integration. A deterministic fixture tool exercises the platform while the Windows budget interface awaits recovery. The physical iPhone client is downstream.

## The operator's workflow

Opening KI shows the Mac's services, tasks, schedules, and tools. A user can find a stopped service, see who owns its configured port, start it, follow startup output, and open its endpoint when ready. A user can select a tool, see its inputs, run it directly or through a model, inspect its result, then test a change and run it again. Each service, task, run, schedule, and tool version has a stable detail URL. Browser refresh and client disconnect leave server-side work running.

| View | Information and actions |
| --- | --- |
| Overview | Show service status, last run, next scheduled run, and safe Start or Stop actions beside each service detail link. Show upcoming finite tasks separately. Mark stale observations when disconnected. |
| Service | Show desired and observed state, management owner, listener, health, model or harness identity when available, start time, last exit, dependencies, and bounded log tail. Show start, stop, restart and open actions according to adapter capabilities. |
| Task and schedule | Show command or tool version, inputs, last outcome, duration, next occurrence and time zone. Support run now, cancellation, create/edit/pause schedules and inspect individual attempts. Keep the schedule visible between runs. |
| Tool library | Browse, create, open, test, run and revise tools. Each tool has input controls, validation, result view, version, example inputs, capability tags, and service dependency links. Budget’s custom interface will be specified after recovery. Other tools can start with schema-generated forms. |
| Run | Show initiating client or schedule, pinned version, queued/start/end times, state, failure reason, and available result. Reconnect by run ID. Sensitive tools control what persists. |

## Workload and ownership contracts

[KI project and artifact taxonomy](taxonomy.md) defines projects, services, tools, and their relationships. Use it for catalog registration and operator-facing labels.

Catalog definitions persist when workloads stop. Discovery inventories current listeners and correlates them with registered services. Represent incomplete process metadata as unknown. A process spotted on a port is insufficient evidence of model identity or KI ownership. Model a long-running service, finite task, schedule, and tool definition separately. Any running attempt references the definition version it used.

Overview and Services share the same service rows. **Running** means the service is live and has passed its startup readiness check. Show **Stopped**, **Starting**, **Unhealthy**, **Failed**, **Port conflict**, and **Unavailable** when applicable. Show **Observe only** in the action column when a compatible listener lacks a verified control path. The detail page explains who controls the listener and which actions are available. Status, timing, and action columns align across rows, including when an action is unavailable. Start uses the configured launch settings. Stop targets a verified instance and requests confirmation. Until Creator has an independent process, its row shows **Runs with KI**.

**Last run** shows the most recent process launch KI recorded, in the browser's local time. Preserve that timestamp after stop and restart of the hub. A process that launches but fails readiness still has a recorded launch. Show **Not recorded** when launch history is unavailable. **Next scheduled run** shows the next explicit service occurrence or **Not scheduled**. Current daily schedules target published tools. Their occurrences and login auto-start do not count as scheduled service runs.

Before starting a service, resolve its declared bind address, TCP port, competing wildcard listeners and dependencies. If occupied, show observable owner, address, PID, observation time, and available remedies. Probe known endpoints using a read-only adapter. Reuse requires a compatible protocol, model identity and an explicit operator selection. Reuse preserves external ownership. Offer a separate explicit takeover action. Preview the instance identity, required permissions, restart recipe and expected interruption. Recheck identity at confirmation. An adapter can adopt a verifiable instance in place or perform a confirmed handoff from its original supervisor. If safe handoff or a reproducible restart is unavailable, explain the blocker and keep the instance external. Record the outcome and reconcile partial failure before retry. If another process wins the actual bind after preflight, surface the bind failure and refresh discovery. Concurrent starts for the same definition converge on one instance. Verify service identity again before signaling a managed instance. Report ready only after its readiness check passes.

The first managed workload is llama.cpp. Storylight follows as a managed application service with an adapter for its local server. Budget and Storylight are candidate tool integrations. The catalog supports additional workload types through adapters as they are introduced.

KI starts automatically at user login. Each managed service has an independent auto-start setting. llama.cpp defaults to manual start. KI operates during a logged-in user session, including while the screen is locked and the Mac is awake. Allow normal system sleep. KI and KI-managed launch recipes must avoid sleep assertions, including the existing setup launcher's caffeinate wrapper. On wake, reconcile processes, ports and missed schedules before dispatch. Power overrides belong to the operator.

Schedules store a named time zone, enabled flag, target version and missed-run/overlap policies. Missed-run behavior is configurable per task and defaults to coalescing missed occurrences into one run when the Mac wakes or KI resumes. When a schedule fires during its own active run, keep at most one pending run and show the count of occurrences combined into it. Show a preview of next occurrences before save. Record scheduled occurrences separately from execution attempts. Use durable occurrence IDs and deduplicate on wake and hub restart. Report cancellation, timeout, failure and interrupted work distinctly. Reconcile live managed services and outstanding runs on restart before dispatching queued work. Make automatic retries explicit for workloads with side effects.

### Target architecture for independent services

KI registers, observes, and sends lifecycle commands to independently supervised services. Each service owns its runtime, versioned release, configuration, data, and logs. KI owns the catalog, operator permissions, schedules, monitoring, and routing. Running state and control capability are separate. An independently supervised service can still receive Start, Stop, or Restart from KI through its verified adapter.

Use a supervisor that survives a KI restart for locally managed services. On macOS, evaluate a dedicated per-user launchd job for each service. On reconnect, reconcile the supervisor identity, listener, release, and health before offering actions. Restarting KI leaves service processes running. Requests that go through KI and depend on its routing can pause during the restart. An explicit stop still reaches only the selected service. An unavailable adapter leaves the current service observable where health can be verified.

Define a versioned registration contract for both new and existing releases. Include the stable service ID, source and release reference, supervisor identity, endpoint and readiness check, configuration and data locations, supported lifecycle actions, required permissions, and pinned dependencies. Reference secrets by their configured locations without storing secret values in the catalog. Preserve the ID, data, and dependent pins during adoption. Validate launch, restart, readiness, and rollback on a disposable instance before any live cutover.

The current KI runtime starts some services directly and serves Creator in-process. Introduce the independent adapter with a synthetic service first, then migrate one existing service at a time. Wishlist is the first candidate because it already has a standalone listener, health endpoint, and separate SQLite directory. Keep its current runtime available for rollback during migration. Creator then moves to its own process and persists project and build state independently. Creator uses KI's authenticated catalog and lifecycle API for registration, dependencies, and release operations.

## Tool lifecycle and API

Each tool gets a private workspace under KI. Constrain its filesystem reads and writes to that workspace at execution time, including child processes. Give model calls opaque handles for imported data. Python is the initial tool runtime. Tools can request local inference through KI. Outbound network access is off by default and individually configurable per tool. A tool manifest declares stable ID, version, input/output schemas, required runtime, permissions, sensitivity, capability tags, service dependencies, and an optional custom view. A service manifest declares stable ID, version, executable or adapter, bind/port policy, readiness probe, lifecycle actions, dependencies, permissions, and health behavior. Service Builder uses the same catalog and conflict rules as service registration. Capability tags use a controlled shared vocabulary such as image generation, text processing, audio transcription, document analysis, and coding. Service dependencies link to catalog IDs, not display-name strings. The tool page shows each tag and linked service. Service pages list dependent tools and indicate which actions need the service running. Mark unavailable dependencies before dispatch and offer their service detail page. The operator edits local source code and parameters in KI. Drafts can be tested against named fixtures. Promotion creates an immutable runnable version. In-flight runs retain their original version. Rollback selects an earlier version for future unpinned runs. The browser, schedules and model adapters invoke the same validated handler. The local model sees only tools enabled for that session. Tool creation and service management are operator capabilities.

The Mac owns execution and durable state. Provide a versioned JSON API with stable IDs for listing definitions, observing state, starting and stopping managed services, submitting and cancelling runs, querying results and managing schedules/tool drafts. A submitted long operation returns a run or operation ID immediately. Use request keys to deduplicate retried commands, structured errors for conflicts and validation, and cursor-based status updates with snapshot recovery. No client requires a Mac filesystem path, shell access, or a persistent socket to follow its work. Ship an API contract and exercise it with a second local client before the iOS milestone.

Initially serve on loopback. Protect browser mutations against cross-origin requests. Later remote access requires authenticated private transport, revocable device credentials, and explicit capabilities. Keep raw inference and service controls behind the Mac API. Store operational metadata separately from payloads. Honor tool-specific retention for inputs and results. Exclude sensitive payloads from operational logs. Retained run metadata must omit sensitive values.

## Acceptance checks

| ID | Observable check |
| --- | --- |
| HUB-01 | Register one service, finite task and schedule. After restart, show stopped definitions, current runs and next occurrence. Each row opens the correct detail page. |
| HUB-02 | Occupy the configured llama.cpp port with an unrelated listener. KI identifies the conflict, starts no duplicate and leaves the listener alive. Repeat with a matching external model, wildcard bind, and a bind race. Verify explicit takeover, subsequent restart, and refusal when the external instance changes before confirmation. |
| HUB-03 | Two concurrent start requests yield one managed process. An unready or crashed service shows diagnostics. Stop and restart affect only the verified managed instance. |
| HUB-04 | Run, cancel and retry a finite task. Kill and relaunch KI mid-run. History and recovered state accurately describe each attempt. |
| HUB-05 | Schedule, pause, resume and edit a task. Exercise sleep, overlapping runs, restart and daylight-saving transitions against explicitly selected policies. |
| HUB-06 | Create a tool, test a draft, promote, run and roll back. A failed draft leaves the active version usable. A run records the version it executed. |
| HUB-07 | Direct browser and local-model calls produce the same fixture result. Refresh during execution preserves the run. Inspect persistent state and logs for sensitive fixture values. |
| HUB-08 | A second client uses the documented API to list services, start a workload, disconnect and retrieve its outcome. A repeated command key starts one workload. Unauthorized requests are denied at the remote-access milestone. |
| HUB-09 | Start llama.cpp from KI. Verify health while locked and awake, absence of KI or workload sleep assertions, and reconciliation after sleep/wake. |
| HUB-10 | A tool and its child process can use its working directory. Attempts to access another tool’s files, including through a symbolic link, fail. |
| HUB-11 | Open the model catalog from KI, inspect the model serving an endpoint and find its notes and benchmark history. See the [model card spec](../005-model-cards/spec.md). |
| HUB-12 | Submit two KI inference jobs to a single managed slot. The second shows its queue position and starts after the first finishes. Cancelling the waiting job prevents dispatch. |
| HUB-13 | When a queued job requires a different model, show the reason for waiting. Allow an explicit operator switch once the active job finishes. |
| HUB-22 | Overview and Services keep each service's detail link and show understandable running and stopped states, last launch, next scheduled run, and the safe row action. An external or conflicting listener cannot be stopped from the row. A fixture service can be started and stopped from the list. Its last launch persists and its next scheduled run reads Not scheduled. |
| HUB-23 | Start an independently supervised fixture through KI, restart KI, and verify the fixture retains its process identity and passes a direct health check. KI rediscovers the same version and can stop it through its verified adapter. A replaced or unverified listener receives no lifecycle command. |
| HUB-24 | Follow the system appearance by default. Operators can choose System, Light or Dark across the KI browser interface. Keep the browser preference across navigation and reloads. The explorer, forms, workflow canvas and status indicators stay legible in each mode. |

## Development client endpoint

KI owns a stable loopback OpenAI-compatible base URL, starts its listener with the hub, and displays a copyable base URL and available model IDs for VS Code extensions, OpenCode and other agent harnesses. Resolve the backend from the service catalog. Route model listing and chat completions, including streaming, tool-call deltas and tool-result follow-ups. Route inference requests through the same FIFO queue as KI work. For external harnesses the scheduling unit is one inference request because the harness owns its tool loop. For KI-managed workflows the scheduling unit is the job. If a backend is offline, report service unavailability and show the service start action. A backend restart preserves the client URL.

If the model process crashes, mark its active job interrupted, retain queued jobs and show the unavailable backend. Restart restores service and permits queued work to proceed. Retry is a separate explicit action on the interrupted job.

| ID | Acceptance check |
| --- | --- |
| HUB-14 | Log in with llama.cpp auto-start off. KI starts and reports the model service stopped. Enable the toggle and confirm the service starts on the next login. |
| HUB-15 | Configure OpenCode and a second OpenAI-compatible client with KI’s advertised base URL. Verify discovery, completion, streaming and a tool-call round trip. Concurrent client requests respect the queue. Restart llama.cpp and reuse the same client configuration. |
| HUB-16 | Crash llama.cpp during a job with another waiting. Verify interrupted and queued states, restart, and confirm only an explicit retry resubmits the interrupted job. |
| HUB-17 | Trigger three occurrences while a schedule is already running. Exactly one follow-up is pending and the UI shows three combined occurrences. |
| HUB-19 | Register Storylight as an application service with start, stop, readiness, endpoint and project-library details. Stopping Storylight does not stop its Ollama or ComfyUI dependencies. |
| HUB-20 | Register a Storylight text-processing tool and an image-generation tool. Each shows controlled capability tags and links to required Ollama or ComfyUI services. A missing service is reported before execution and the run resumes only after explicit retry. |
| HUB-21 | Filter the tool library by capability and service. Open a linked service from a tool, and find dependent tools from a service detail page. |
| HUB-18 | Run a Python fixture tool in its workspace, call local inference through KI, and verify external network access is denied by default. Enable access for this tool and verify another tool remains restricted. |

## Inference scheduling

Queue KI-managed jobs in submission order. A job owns its inference slot through tool waits until it completes, fails or is cancelled. Expose queue state through the UI and API. Agent interleaving and context offloading are deferred.

### OpenCode development workspace

OpenCode has a dedicated workspace from Services. It shows the working folder and its sessions, agent activity and permission requests, and a separate inspector for files, session changes, and tasks. The active inference model and OpenCode server state are visible in the toolbar. Existing Creator and service build links retain their context.

The project picker lists Creator projects by title and offers a local folder browser with breadcrumbs. Start browsing from the current checkout or the configured Creator project root. Users can paste an absolute path for direct navigation. Choosing a named Creator project retains its Creator context. Closing the picker keeps the current project and session open.

Choose Plan or Build per session and submit a task from the composer. Keep unsent text when switching sessions. Plan is the initial selection. Both modes use OpenCode's native agent and existing permission flow. Display tool activity separately from prose, with inputs, outputs, and errors available for review. A completed turn updates session changes. The file browser previews regular text files within the selected folder.

| ID | Observable result |
| --- | --- |
| HUB-OC-01 | Open the workspace from Services, choose a folder, switch sessions, and return without losing an unsent task. |
| HUB-OC-02 | Choose Plan or Build, submit a task, and see tool calls, approval requests, and tracked tasks as the agent works. |
| HUB-OC-03 | Browse a nested file and inspect added and removed lines in a session patch. Preview stays within the working folder. |
| HUB-OC-04 | Submit a request that exceeds the active model context. The OpenAI-compatible endpoint preserves the backend's context-limit message and HTTP status so OpenCode can display the cause of the failed turn. |
