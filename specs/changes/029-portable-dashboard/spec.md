# Keep the KI dashboard usable when host services are unavailable

Cloud 02 · Verified on Linux and macOS · [Mac results](evidence/2026-12-26-mac.md) · 2026-12-26 · `service/ki` in `platform/ki` · [Baseline 6df2098](https://github.com/CoalMiner122113/KI/commit/6df2098262b7d8a8d1131ef6c8bf37827bab20c7)

A user on a clean Linux host can open KI, inspect saved work and see which services are unavailable. A failed host observation affects only the corresponding row. KI still checks whether it can safely control each workload. This change covers the dashboard, its shared API and the controls it exposes. Existing [hub requirements](../../004-hub/spec.md) and [API contract](../../004-hub/api.md) apply.

| ID | Acceptance | Verification |
| --- | --- | --- |
| PD-01 | On Linux without Mac utilities, Overview renders. Authenticated state and updates return HTTP 200. Preserve access checks, response shapes and cursor semantics. | Verify HTML, both authenticated routes, missing credentials, inference-only credentials and invalid origin. An unchanged cursor returns null state. |
| PD-02 | Each failed host probe shows Unavailable and a short, safe reason in Overview, Services and the affected detail view. Preserve service IDs, configured metadata and last launch time. | Simulate missing executables, denied access and timeouts. Check the rendered UI and ensure it reveals no raw command, private path or credential. |
| PD-03 | Saved work remains readable when probes fail. Preserve tools, runs, schedules, suites, queue, model metadata, registered service definitions and endpoint. | Seed synthetic records. Compare healthy and degraded snapshots. Open projects, specs, tools, schedules and run history through existing read paths. |
| PD-04 | Healthy services, including other generated services, remain visible when one probe fails. Recovery updates the cursor. Unexpected application and database errors remain visible. | Test a healthy sibling, a failing sibling, repeated reads and recovery. Inject a programming or database error and verify it is not hidden as an unavailable service. |
| PD-05 | Unsupported lifecycle controls are unavailable in the UI and rejected server-side before side effects. Unknown listener state never means a port is free. Preserve foreign ownership, identity checks, readiness and sandbox enforcement. | Exercise direct action requests, a stale client, a foreign listener and a generated-service restart with unavailable checks. Assert no launch, signal, termination or adoption on rejection. GET requests perform no lifecycle commands. |
| PD-06 | Keep working Mac behavior and portable coverage. Report Linux and Mac results separately, including exclusions and their causes. | Run the [verification plan](plan.md) and attach evidence. Require full Mac verification before final acceptance. |

No new supervisor, execution backend, inference runtime, service migration or Linux sandbox is in scope. Leave unrelated Creator builds and platform-specific execution tests intact. See [tasks](tasks.md) and [baseline evidence](evidence/2026-12-26-baseline.md).
