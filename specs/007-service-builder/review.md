# Service Builder verification

## Existing service lifecycle implementation

Implemented explicit service registration and catalog display. Creating a project in an editor does not add it to KI automatically. The Services page now lists the built-in Storylight adapter alongside llama.cpp and any promoted generated services. Storylight's existing status/control adapter remains separate; it was not started, queried, or tested during this implementation.

Generated service promotion now creates a versioned KI workspace and launch recipe without starting the service. Promoted definitions appear in Services while stopped and receive detail pages with managed start/stop/restart controls. Start checks port conflicts and the health endpoint. KI's SIGTERM shutdown handler stops KI-managed generated services. Rollback creates a new version from the selected earlier definition.

Validation performed with a temporary synthetic standard-library HTTP health service in a temporary KI home: readiness, occupied-port rejection, graceful shutdown, restart/readiness, promotion, stopped catalog entry, managed start/stop/restart, and rollback to a new version all passed. `python3 -m compileall -q ki`, `python3 -m py_compile ki_ctl.py`, and `git diff --check` passed. JavaScript syntax and browser rendering were not separately verified because no JavaScript runtime was available in the shell. No Storylight endpoint, process, status adapter, or integration test was used.

The KI update for the service lifecycle implementation was installed and its `/health` endpoint returned ready. `ki_ctl.py install` hit `launchctl bootstrap` error 5 twice; direct bootstrap of the same validated LaunchAgent succeeded. Installed service-builder, UI, and Storylight-adapter files matched the workspace versions by SHA-256.

Remaining first-iteration limits are recorded in the spec: arbitrary existing project folders need a built-in adapter or generated definition; generated services have no dependencies and use the fixed local Python HTTP contract; forced KI termination may leave a listener that is reported as a conflict; generated service takeover and richer dependency checks are not implemented.

## Workflow and spec revamp

The service candidate form and review page now collect the versioned structured spec, show its generated Markdown and edit the executable workflow graph. Promoted services expose the spec and operator workflow on their detail view. Saving changes to a promoted definition creates a new stopped version and requires the service to be stopped. Workflow runs enter KI's normal run queue; process lifecycle remains in the service adapter. Generated service status is looked up without calling the Storylight adapter. The revamp is installed, and KI's `/health` endpoint returned ready. Browser rendering was not verified. No Storylight status, endpoint, or process was used for its implementation or verification.
