# Local API

Base address is `http://127.0.0.1:18765`. Use bearer authentication. The client key authorizes inference. The operator key authorizes the full API. The UI launcher supplies the operator key to the browser using a fragment. The UI exchanges it for an HTTP-only browser session scoped to the local origin. KI, Creator, and OpenCode share that session across tabs. Browser sign-in expires after 12 hours and can be cleared from Services. All POST endpoints accept a JSON object. Errors return an HTTP error status and an `error` field.

| Interface | Contract |
| --- | --- |
| GET /v1/models | Lists the selected ready backend model in OpenAI format. |
| POST /v1/chat/completions | OpenAI chat request including explicit model, messages, optional tools and streaming. Requests enter the local inference queue. A structured backend rejection preserves its HTTP status and message in `error.message`. |
| GET /api/v1/state | Snapshot of service ownership/readiness, tools, models, runs, schedules, suites, endpoint and inference queue. |
| GET /api/v1/updates?after=CURSOR | Returns a new snapshot on change. An unchanged cursor returns null state. A missing or stale cursor returns current state. |
| GET /api/v1/manual/directories?project=ID | Operator-only metadata for the About & Manual directory view. `project` is optional and selects a visible Creator project by ID. |
| POST /api/v1/service/{action} | start, stop, restart, reuse, takeover or auto. Start/restart accept a model ID. Reuse and takeover require the observed PID and instance token. Auto takes an enabled boolean. |
| POST /api/v1/tools/save | Tool ID and draft object containing Python code, sample input, optional input_schema/output_schema, network and sensitive booleans. |
| POST /api/v1/tools/promote, /api/v1/tools/rollback | Promote the draft by ID or set the active published version by ID and v. |
| GET /api/v1/tools/{id}, /api/v1/tools/{id}/{version} | Fetch draft and available versions or inspect an immutable published definition. |
| POST /api/v1/runs | Submit tool, v, input and optional via (direct or model) and model ID. Version zero tests a draft. Optional Idempotency-Key header. Returns a run ID. |
| GET /api/v1/runs/{id} | Current status, timestamps, origin and result/error. Sensitive results are available only in the current process lifetime. |
| POST /api/v1/runs/cancel, /api/v1/runs/retry, /api/v1/queue/cancel | Cancel or retry by ID. A retry starts a separate run. Waiting inference requests can be removed. |
| POST /api/v1/schedules/preview, /api/v1/schedules | Preview takes time and zone. Create/update includes tool, published v, input, enabled, missed (once or skip) and optional existing id. |
| POST /api/v1/models/register | Supply id and file under the shared models directory. Checksum all shards before registering or relinking. |
| GET /api/v1/models/{id}, POST /api/v1/models/note | Read a card’s notes and evaluation history, or add a dated operator note with model and note. |
| POST /api/v1/suites, GET /api/v1/suites/{id} | Publish or inspect suite revisions. Each case has a name, prompt and expected substring. |
| POST /api/v1/models/evaluate | Run model against suite and revision. Model-card history records settings, individual results and timing. |

The state snapshot includes Xcode, Visual Studio Code and OpenCode application status and observed process IDs. The llama.cpp service exposes context_size for its next launch and active_context from the live endpoint when available. POST /api/v1/service/settings accepts a positive integer context_size in tokens. Start and restart also accept context_size. Saving settings takes effect at the next launch.

## About & Manual

`GET /api/v1/manual/directories` returns `directories` and `projects`. Directory entries contain `id`, `title`, `path` (string or null), `origin`, `description`, and `available` (boolean). A verified selected project can also include `files`, a list of known specification and version manifest names. Project picker entries have an `id` and `title`. Missing or unknown project IDs leave the standard directory list available. The endpoint accepts no filesystem path and returns no file contents.

The state snapshot also includes the KI-managed OpenCode server under `opencode`. Its process status is independent of the desktop app. The operator API exposes these project-scoped routes:

| Method and path | Purpose |
| --- | --- |
| POST `/api/v1/chat/start`, `/api/v1/chat/stop` | Start or stop the authenticated loopback OpenCode process |
| GET `/api/v1/chat/status` | Retrieve the OpenCode server state and active inference model |
| GET `/api/v1/chat/project?project=…` | List sessions in an absolute project folder and show discoverable skills |
| POST `/api/v1/chat/create` | Create a session in the supplied `project` |
| GET `/api/v1/chat/session?project=…&session=…` | Retrieve transcript, execution status, tracked tasks, and pending requests |
| GET `/api/v1/chat/files?project=…&path=…` | List visible entries in a workspace folder using a relative path |
| GET `/api/v1/chat/file?project=…&path=…` | Preview a regular UTF-8 text file by workspace-relative path |
| GET `/api/v1/chat/events?project=…&session=…` | Subscribe to session refresh events over SSE |
| GET `/api/v1/chat/diff?project=…&session=…` | Retrieve OpenCode's recorded session diffs |
| POST `/api/v1/chat/prompt`, `/api/v1/chat/cancel` | Submit `text` with optional `agent` (`plan` or `build`) and `skill`, or interrupt the selected `project` and `session` |
| POST `/api/v1/chat/permission`, `/api/v1/chat/question` | Resolve a pending `request` belonging to the selected session |

Prompt submissions from KI use its active llama.cpp model through the existing inference queue. The KI-managed OpenCode process enables its `ki-local` provider in its own configuration. Permission replies allow one operation or deny it. Projects and session histories are managed by OpenCode. A future agent adapter can implement the same KI chat routes.

Tool Builder uses the standard runs endpoint with tool `tool-builder`, a published version, and input containing id, brief, sample and expected. To import a completed candidate, POST `{"run":"<run-id>"}` to `/api/v1/tools/from-builder` using operator access. The response contains the new unpublished tool ID. Testing a draft with an expected value adds a boolean fixture_passed to its completed run detail.

Run details can include a `diagnostic` object with a machine-readable `code`, `stage`, `summary`, and `next_step`, plus an observed `exception`, `line`, `column`, or `exit_status` when available. A fixture mismatch can have a diagnostic even when the tool process completed. Sensitive runs use a redacted diagnostic.

## Private companion API

KI can run a dedicated device listener on loopback using `--device-port`. A private HTTPS proxy forwards `/ki-device/v1/` to that listener while preserving the hostname and path. Creator enrollment is managed through the local operator API at `GET /api/v1/creator/companion` and `POST /api/v1/creator/companion` with action `host`, `enroll` or `revoke`. The enrollment response returns the token once.

The device listener accepts a scoped bearer token. Creator supports `GET /ki-device/v1/creator/projects`, `GET /ki-device/v1/creator/projects/:id`, `GET /ki-device/v1/creator/projects/:id/specs/:revision` and `POST /ki-device/v1/creator/projects/:id/feedback`. Feedback includes a submission UUID, a kind of `suggestion` or `feedback`, text, and an optional spec revision. Replaying the same submission returns its existing receipt.

## Change specs

The operator API exposes the global index at `GET /api/v1/changes`, canonical changes at `GET /api/v1/changes/<id>?revision=<number>`, and historical requirements at `GET /api/v1/changes/library/<id>`. Under the same prefix, POST create, import, save, preview, turn or approve. Mutations carry a request UUID, and updates carry the displayed base revision. OpenAI turns require the digest returned by preview. POST settings configures the model and Keychain credential. Mac-only retry, evidence, integrate and delivery actions address an approved repository group.

Enrolled devices with author access can use the narrower `/ki-device/v1/creator/changes` routes. Existing feedback enrollments retain their original access.
