# KI

KI is a personal AI hub hosted on this Mac. It uses local model inference and OpenCode for agentic work, with one operator interface for services, scheduled work, and versioned tools. Private device clients follow the local hub.

| Feature | Status |
| --- | --- |
| [Local inference and agent baseline](specs/001-local-baseline/spec.md) | See [verification and review](specs/001-local-baseline/review.md) |
| [KI hub requirements](specs/004-hub/spec.md) | First pass installed locally |
| [Model cards and personal benchmarks](specs/005-model-cards/spec.md) | Local cards, notes and benchmark runs implemented |
| [Service Builder](specs/007-service-builder/spec.md) | Specified as a post-first-pass build system |
| [Tool Builder](specs/006-tool-builder/spec.md) | Installed and verified with a generated word-count tool |
| [Budget analysis tool and local UI](specs/003-budget-tool/spec.md) | Candidate follow-on alongside Storylight |
| [Private device access and service operation](specs/002-private-access/spec.md) | Specified, pending device enrollment and acceptance |
| [iOS App Catalogue](specs/015-ios-app-catalogue/README.md) | Implemented in the checkout. Storylight Companion has a development build installed on an iPhone. |
| [Wishlist Companion](specs/018-wishlist-companion/spec.md) | Native iPhone and Mac build candidate. Signed device and iCloud checks are tracked in [local QA](specs/018-wishlist-companion/evidence/local-qa.md). |
| [About & Manual](specs/017-about-manual/spec.md) | Implemented in the KI sidebar |
| [KI Learning](specs/023-learning-workspace/spec.md) | Standalone Mac service and iPhone companion installed. See [acceptance evidence](specs/023-learning-workspace/evidence/local-qa.md). |
| [Savour](specs/changes/036-savour/spec.md) | [Mac recipe library and MCP setup](services/savour/README.md) with a [read-only iPhone companion](ios/SavourCompanion/README.md). Source verified on disposable data. |
| [Inventory](specs/changes/037-inventory/spec.md) | [Mac setup and sharing](specs/changes/037-inventory/operator.md) and [Inventory Companion](ios/InventoryCompanion/README.md). [Mac deployment and owner iPhone sync verified](specs/changes/037-inventory/evidence/2027-01-02-delivery.md). |
| [Creator Companion](specs/024-creator-companion/spec.md) | iPhone source and KI device API. See the [connection guide](ios/CreatorCompanion/README.md). |

## Renew iPhone companion apps

Run `python3 ki_ctl.py ios status` to see the last verified signing deadlines. The [Mac renewal guide](specs/changes/035-ios-renewal/operator.md) covers the first physical install, six-hour checks, and optional private Tailscale delivery using the host `ios-install` skill. Renewal is off by default and pins one reviewed app revision.

## Configure inference and hand off a spec

Open **Inference** to select a KI-managed runtime (llama.cpp, Unsloth or oMLX), LM Studio or another OpenAI-compatible server. Set the model ID, endpoint, context window, output budget, temperature and top P, then save the named profile. The outer wheel selects the runtime and the inner wheel selects one of its available models. Copy the harness URL in the center, check status and context, or start and stop a KI-managed instance. The wheels, detailed fields and export preview share the selection. For KI, compare the requested settings with the loaded model and context and use the explicit start or restart control when needed. For an external server, load the model there and use **Check endpoint & list models** to discover its advertised IDs.

For [Unsloth](specs/changes/ki-unsloth/spec.md), choose the Qwen4 or DeepSeek 64K saved profile. Check the quantization and use **Switch runtime and load** to replace the active model. KI runs Unsloth’s Apple Silicon build of llama-server. Store complete GGUF bundles under `/Users/Shared/Models/Unsloth`. Keep each bundle in its own directory with its verification manifest. Selecting a profile only previews the configuration. Existing llama.cpp and oMLX models retain their separate evaluation histories.

Under **Harness handoff**, download the project OpenCode configuration, a cURL request or the connection JSON. Set the named key variable in the harness environment. For KI, **Copy client key** supplies its value. The OpenCode export targets the provider format used by the installed Mac setup and enables that profile for the project. Merge the fields when the project already has an OpenCode configuration.

Open **Specs** to read a document, write Markdown, preview it and save a revision. **Draft from this spec** starts an editable copy of a library document. Download the resulting Markdown or open its project path in your coding harness for planning, implementation and verification.

KI resolves source owners through the [ownership registry](ki/ownership.json). Changes live in the initiating checkout under `specs/changes/<change-id>/`. New project checkouts default to `~/Developer/KI/projects/`. The [workspace cutover procedure](specs/026-spec-driven-ki/relocation.md) covers existing checkouts. An authoring enrollment from **Creator → iPhone setup** enables mobile editing and approval.

See the [post-first-pass todo list](TODO.md) for proposed tools and follow-on integrations.

The [MacBook AI setup](../../../../Documents/ChatGPT/Macbook%20Setup/README.md) owns the installed runtime, model inventory, and OpenCode configuration. Its [setup guide](../../../../Documents/ChatGPT/Macbook%20Setup/docs/SETUP.md) describes starting llama.cpp and using OpenCode locally. Use the existing server when port 18080 is already occupied by the expected process.

The workflow follows the [SDD Bible snapshot](../../../../Documents/ChatGPT/Macbook%20Setup/reference/windows/docs/WORKFLOW.md). Each feature has a specification, implementation plan, ordered tasks, and verification evidence. Keep weights, credentials, and private transcripts outside Git.

## Develop in KI

Start with [AGENTS.md](AGENTS.md). This repository owns KI, Creator, and the [Storylight iPhone project](ios/StorylightCompanion/README.md). The Mac Storylight service has its own Git checkout at `~/Developer/KI/services/storylight/`. Use the [catalogue source record](specs/015-ios-app-catalogue/source-baseline.md) to match the two trees. Creator's checkouts under `~/Developer/KI/projects/` and `~/Developer/KI/tools/` hold project and tool history. MacBook Setup holds the host configuration and model inventory.

Run `python3 -m unittest discover -s tests` for KI. For local UI work, run `python3 -m ki.server --home "$(mktemp -d)" --port 18767` from this checkout. The separate home keeps development data out of the installed hub.

## Open and operate KI

**Inference** is the landing page. **Overview** brings recent runs, upcoming schedules and service health together. Use **Services → Needs attention → Inspect** for a recovery hint. The controls depend on current host and process ownership checks. Use **Lock** to end this browser session.

Open **Open KI.command** from Finder, or run `python3 ki_ctl.py open` in this repository. The launcher opens the browser with local operator access. Use **Services → llama.cpp** to start the selected model, inspect a port conflict, or reuse a compatible external endpoint. KI listens on port 18765 and llama.cpp uses 18080. Select **Copy URL** and **Copy client key** in the dashboard for an OpenAI-compatible provider in OpenCode or a VS Code extension.

Open **Services → KI Learning** to generate, review, and study courses. Use **Manage** on its service card for independent start, stop, and restart controls. Start a local model before beginning the questionnaire. Use **iPhone setup** to enroll the [Learning Companion](ios/LearningCompanion/README.md) on your private connection.

For agent sessions inside KI, start a model in **Services → llama.cpp**, then open **Services → OpenCode** and start its server. Enter a project folder on the Mac and create or resume a session. KI shows replies, tool activity, permission requests, and session diffs. The skill picker lists skills OpenCode discovers for that project and asks the agent to load the selected skill with your prompt. OpenCode keeps the session history and uses the active KI model for turns sent from KI. The OpenCode server listens privately on port 18766. Xcode and VS Code process status live under **Development Apps**.

On narrow screens, open **Workspace and sessions** to change folders or conversations. Use **Go to draft** to focus the prompt and **Pending requests** beside the folder and revision to return to the decisions. These shortcuts only move focus.

**If OpenCode shows “Session stale”**, keep editing your draft. KI keeps the last transcript visible and pauses Run task, Cancel turn and request actions until it gets a fresh session. A failed read or a three-second wait triggers the warning. Each read times out after ten seconds. For connection failures, timeouts and HTTP 502, 503 or 504, KI retries up to five times, waiting 1, 2, 4, 8 and 8 seconds. If polling stops, use **Refresh session** to read once. If KI locks, unlock it first.

**If a task or decision has no confirmation**, it may already have reached OpenCode. KI never resends it automatically. Wait for an updated session, check the folder, revision, transcript and any remaining requests, then choose **Review complete**. This clears the warning without sending anything. Submit again only if you are sure it is needed. Check the session before retrying from a reloaded page or another tab, where the pending action guard is unavailable.

Use **Tools → sum-values → Run** for a first run. Select a published version, check the input and permissions, then run directly or through the model. **Schedule this version** previews three occurrences. **Runs** filters by tool, version, status, origin and date. Use **Draft** and **Checks** to edit and test a new version before promotion. Python tools define `run(data)`; the provided `infer(messages)` function requests local inference through KI. Schedules run published versions daily at a named local time. A spring-forward gap skips that day's nonexistent time and a fall-back repetition runs at its first occurrence. Use **Models** for file registration, notes and local smoke tests. **Preview in Inference** selects a model without saving or loading it. Open **Evaluations** to compare results, plan trials or check history. Creator’s **Model assignments** control later jobs. Existing agent-model and coding-agent scoring proposals are tracked in TODO.md.

Run `python3 ki_ctl.py install` after editing this checkout to update the installed copy and reload the LaunchAgent. The hub stores its database, service log, keys and workspaces under `~/Library/Application Support/KI`. Login startup uses `~/Library/LaunchAgents/local.ki.hub.plist`. The per-service startup toggle for llama.cpp defaults to off. To stop the hub for the current login session, use `launchctl bootout gui/$(id -u)/local.ki.hub`.

[Interface checks](specs/changes/031-interface/evidence/2026-12-30-linux.md) · [Local API](specs/004-hub/api.md) · [First-pass tasks](specs/004-hub/tasks.md) · [Verification](specs/004-hub/review.md)

### Existing Creator projects

Open **Projects** and choose a project title to reach its workspace. Use **Chat** for discussion. In **Specs**, choose **Draft from this spec** on a baseline or **Edit spec** on a current editable revision. **Ask KI** opens discussion beside the document on wide screens. **Review for queue** prepares the chat command for an eligible saved revision. Review the scope and criteria before confirming. **Services → OpenCode** opens the OpenCode integration for an existing checkout. For new work, use the spec and inference handoff described above. The [Creator specification](specs/010-creator/spec.md) documents the earlier project workflow.

## OpenCode Desktop

The installed login hub starts a password-protected OpenCode 1.x server on loopback port 18766. In Desktop, add `http://127.0.0.1:18766` with username `opencode` and the password from **Inference → OpenCode Desktop → Copy server password**. Make it the default server. Open KI from the workspace or platform checkout. Launch Desktop from the Dock on subsequent logins.

An operator launch, restart or adoption updates the shared project configuration after readiness. **Sync loaded model** retries the update. KI checks recent session token usage before a smaller window is applied. If blocked, review the named conversation and use `/compact` there to approve summarization, or keep the larger window. The server indicator reports the managed process. Desktop connections and its own local backend are controlled by Desktop.
