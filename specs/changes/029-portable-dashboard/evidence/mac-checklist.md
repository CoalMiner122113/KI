# Mac verification checklist

The [Mac rerun](2026-12-26-mac.md) passed PD-05 and PD-06 on the revised source. The first Mac run passed the 177-test suite and uncovered three additional Desktop failures. The [revised Linux report](2026-12-26-desktop.md) records the correction and patch hashes.

## Before integrating

In the platform/ki source checkout, record local changes and revision. Review the complete diff against `6df2098262b7d8a8d1131ef6c8bf37827bab20c7`. Choose one patch and use `git apply --check --whitespace=error "$patch"` first. Review any changed base or overlapping edits.

- On Cloud 01, use `Cloud-02-revised-integration.patch` for runtime and tests. Reconcile evidence separately with local handoff documents.
- If the initial Cloud 02 integration patch is already applied, use `Cloud-02-desktop-only.patch` for the four changed code and test files.
- The complete `Cloud-02-revised-review.diff` includes the source, tests and Cloud change record against Cloud 01. It overlaps both patches.

## Required checks

Run from the owning checkout on macOS with loopback, executable temporary storage, time zone data and nested sandbox access. Record OS, source revision and uncommitted diff, command results and counts. Use the local change folder name for the strict check if it differs.

```sh
git status --short --branch
git rev-parse HEAD
sw_vers
python3 --version
node --version
ls -l /usr/bin/sandbox-exec /usr/sbin/lsof /bin/ps /bin/launchctl
HOME="$(mktemp -d)" python3 -B -m unittest discover -s tests -p test_portable_dashboard.py -v
HOME="$(mktemp -d)" python3 -B -m unittest discover -s tests -v
node --check ki/web/app.js
node --check ki/web/inference.js
node --test tests/evaluation_scores.cjs
python3 scripts/check_specs.py
python3 scripts/check_specs.py --strict specs/changes/029-portable-dashboard
git diff --check
```

- **PD-01, PD-02, PD-03** — Start an isolated hub on unused loopback port 18767 with a temporary home. Check authenticated Overview, Services, Inference, Development Apps, service details, the project and spec explorers, tool version, paused schedule, run result and endpoint. Check browser session and invalid credentials, origin and unchanged updates. Confirm real Mac process and listener inventory. Check standalone Learning when registered and integrated Learning when absent.
- **PD-04** — Use disposable fixtures to compare a healthy sibling with a denied or timed-out probe and restored service. Confirm cursor change and later stability. Verify launch history survives reload. Confirm normal HTTP health failures still show Unhealthy.
- **PD-05** — Exercise only isolated workloads. Built-in ports and launch agent labels may still refer to real services. Use disposable ports, test labels and temporary plists in a test account. Check macOS lsof no-match and occupied output, ps identity, launchctl loaded and unloaded observations, readiness and foreign listener refusal. Check sandboxed generated start, stop and restart, changed PID and wildcard bind rejection, failed restart preflight and post-launch cleanup. Verify inference reuse and takeover reject stale identity, preserve queue guards and check Desktop sync with fixtures. Verify actual sandbox denial and network opt-in. Keep installed services, real models and operator data untouched.
- **PD-05 Desktop** — Confirm the 16 dashboard tests pass, including stale reuse, stale takeover and reuse during running inference. Each of these three POSTs must return 400 before OpenCode startup or session requests, settings changes, synchronization, launch or signal. Repeat the original `check_preflight.py` with an isolated HOME and `PYTHONPATH=.` if available. Verify rejection if identity changes or inference starts during preflight. Check valid reuse, sync and profile limits in a disposable project.
- **PD-06** — Require unfiltered discovery (183 cases at this revision, including the 22 Linux exclusions), six Node passes, syntax and traceability checks, and reviewed host evidence before acceptance. Record failures individually. Keep credentials and real project data out of evidence.
