# First-pass implementation review

Verified on the target Mac on 2026-11-19. KI is installed as the user LaunchAgent local.ki.hub. The hub listens on 127.0.0.1:18765. The initial managed inference service is llama.cpp b12531 serving qwen3-coder-next on 127.0.0.1:18080. Tests configured OpenCode for a disposable invocation.

| Criteria | Evidence |
| --- | --- |
| HUB-01, 04, 05, 17 | SQLite recovery, immutable version pinning, cancelled-run persistence, spring DST handling and three overlapping daily occurrences checked in the test suite. Scheduler and tool worker have separate execution threads. |
| HUB-02, 03 | Live port 18080 conflict test refused startup and preserved the unrelated listener. Reuse of a real external model succeeded. An outdated identity token was rejected. Explicit takeover and service restart succeeded. Starts are serialized and stop rechecks the listener immediately before signaling. |
| HUB-06, 07 | Direct sum-values and the live model-mediated tool call both returned total 10. The failed-draft test preserved the published version. WebKit rendered the tool workspace and run history. |
| HUB-08 | Independently submitted two HTTP requests using the same idempotency key and verified the same run ID. A later request fetched its completed result. Remote enrollment belongs to the device milestone. |
| HUB-09, 14 | Per-user LaunchAgent bootstrap, refresh and health checks passed. The llama.cpp launch command contains no sleep assertion. Physical screen lock, overnight sleep/wake and a fresh login with both auto-start settings require a user-session transition and remain unverified. |
| HUB-10, 18 | Real macOS sandbox checks verified workspace writes, rejected a neighboring file read through a symlink, rejected a direct read by a child interpreter, blocked default socket access and allowed an opted-in connection. A separate sensitive fixture called KI from its restricted Python workspace. |
| HUB-11 | Model card displayed in WebKit. Local benchmark completed and retained its case result in card history. Agent and coding-agent ranking rubrics are deferred. |
| HUB-12, 13 | FIFO, cancellation and wait-for-model tested deterministically with a controlled service. A live request waited for qwen3.8-27b, completed after the explicit switch, and the service returned to qwen3-coder-next. |
| HUB-15 | Local HTTP client and OpenCode both reached the advertised endpoint. Completion, streaming terminator, function call and result continuation succeeded. Backend restart preserved the client URL. |
| HUB-16 | Persisted interrupted-run and queued-run recovery tested. A fault test terminated the managed llama.cpp process during a model job. KI marked it interrupted, preserved the following job through restart, and completed a separate explicit retry. |

## Commands and scope

- `python3 -m unittest discover -s tests -v` ran 11 checks successfully.
- `python3 ki_ctl.py install` installed the working tree and verified readiness.
- `python3 scripts/check_local.py` exercised run submission, request deduplication, deterministic output, model discovery and a completion on the installed build.
- `python3 scripts/check_clients.py` exercised a real model tool call, SSE, an isolated OpenCode provider configuration and a synthetic evaluation.
- A WebKit client loaded overview, service, tool, schedule editor, run history and model details from the installed server. [Rendered overview](evidence/overview.png).

The first live sandboxed tool failed during Python startup. The profile now imports macOS dynamic-loader support. Subsequent fixture, child-process, isolation and inference tests passed.

## Fresh review disposition

A separate read-only OpenCode plan session reviewed the implementation. Its cancellation, external ownership and symlink concerns were checked with executable regression cases. The cancellation update persists across restart. A responding external model requires explicit reuse. Filesystem enforcement applies to the child interpreter and symbolic links. The stop path now re-reads the listener PID and instance identity immediately before signaling. The live takeover/restart test passed after this change.

## First-pass boundaries

Scheduled tasks are daily and use a selectable IANA time zone. Service management initially targets llama.cpp. Run inputs and results marked sensitive remain in process memory. A hub restart interrupts active runs. The loopback API and two bearer credentials provide local access. Device enrollment, custom budget screens, Storylight and tool-building assistants are tracked in the project backlog.

## Service dashboard verification

HUB-22 passed in WebKit with a disposable KI instance. At phone width, Overview showed the stopped fixture, its detail link, and its next-run state. A row action started the fixture and recorded its launch time. The Services row stopped it and retained that timestamp. Reopening the fixture hub database preserved the history. The external listener and embedded Creator rows had no Stop control. All 75 KI regression tests passed.

The installed browser assets were updated while the existing KI and service listeners kept their PIDs. Launch-history recording loads the next time KI starts. Earlier launches without available timestamps display **Not recorded**.
