# Working on KI

For sessions working on KI, [KI session context](specs/SESSION.md) describes the hub, the harness endpoint and how to pick up a spec.

Read [README.md](README.md) for the project map and startup. For a feature, read its spec, plan, tasks, and evidence under `specs/` before changing behavior. Update the corresponding acceptance checks and report the checks you ran.

## Work in the owning checkout

| Work | Checkout and entry points |
| --- | --- |
| KI hub, Creator, catalogue, and orchestration | This checkout. Start with `ki/server.py`, `ki/engine.py`, `ki/web/`, and `tests/`. iOS catalogue state and release handling live in `ki/creator_ios.py`, `ki/creator_catalog.py`, and `ki/project_versions.py`. |
| Storylight iPhone app | This checkout, `ios/StorylightCompanion/`. Read its [development guide](ios/StorylightCompanion/README.md) and [companion specification](specs/016-storylight-companion/spec.md). |
| Savour Mac service and iPhone app | This checkout owns [services/savour](services/savour/README.md), `ki/service_savour.py` and [ios/SavourCompanion](ios/SavourCompanion/README.md). Follow the [change](specs/changes/036-savour/spec.md) and run the service, Swift and MCP checks on synthetic data. |
| Storylight Mac studio | The separate Git checkout is `~/Developer/KI/services/storylight/`. Read its `AGENTS.md` and run Git commands in that checkout. The app is a Python server with a browser UI. |
| Creator projects and published tools | On this Mac, `~/Developer/KI/projects/` and `~/Developer/KI/tools/`. Open the owning project in Creator and check its version manifest. The Storylight project checkout there holds planning and version records. The Mac studio and iPhone client are in the source checkouts above. |
| Host setup, inference and OpenCode | The `~/Documents/ChatGPT/Macbook Setup/` repository owns machine setup. KI owns integration and operator controls. |

Use `git status --short --branch` in each affected checkout before editing. Record the exact service and app source revisions for cross-repo changes. A Git commit records source. Creator publication, service rollout, and development signing or installation have their own workflow.

## Resolve spec and source ownership

Use `ki/ownership.json` and `ki.ownership.resolve` to resolve a component before editing. Use the Mac's configured workspace root. Preserve catalogue IDs and separate project checkpoints, releases, and installed runtime copies. Canonical changes belong under `specs/changes/<change-id>/` in the initiating project repository. See [KI change requirements](specs/026-spec-driven-ki/spec.md).

## Run and verify

For iPhone delivery, use the Mac's `ios-install` skill in a shell-enabled KI session. See the [companion renewal guide](specs/changes/035-ios-renewal/operator.md) for `python3 ki_ctl.py ios status`, enrollment and scheduling. Keep signing, private hosting and installation separate from catalogue publication. A hosted build alone does not confirm installation.

- For KI Python changes, run `python3 -m unittest discover -s tests` from the root. The integration checks bind loopback ports and some cases require access to the macOS sandbox runner. For browser changes, run `node --check` on edited scripts and check the affected workflow in a browser.
- For a separate KI test instance, run `python3 -m ki.server --home <temporary-directory> --port 18767`. Read test operator credentials directly from that instance when needed. Keep keys out of logs and evidence. KI's built-in service controls may still refer to the normal local service ports, so use temporary fixtures and avoid operating those services from an isolated instance.
- For Storylight, keep the Mac authoritative. The phone reads local snapshot copies and shares proposed feedback. Evolve the [snapshot contract](specs/016-storylight-companion/contract.md) with the exporter and mobile reader, and use synthetic books to check compatibility.
- Keep books, transfers, snapshots, models, runtime databases, credentials, local build products, and user IDE state outside Git. Keep logs and screenshots with real project data out of verification evidence.
