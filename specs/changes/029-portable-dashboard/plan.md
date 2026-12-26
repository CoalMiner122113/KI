# Plan

[Cloud 01](../028-portable-launcher-tests/evidence/2026-12-24-linux.md) served HTML on Linux but returned 503 for authenticated state. [The shared snapshot](../../../ki/server.py#L375) reads host observations before returning stored data. [Overview](../../../ki/web/app.js#L792) waits for this response. Isolate individual observations so KI can return usable platform data alongside explicit capability failures.

## Implementation boundaries

1. Start with failing tests using the real handler and synthetic records. Cover both routes. Compare with a healthy response. Preserve null for absent optional registrations and stable list and object types. Keep volatile observations out of the cursor digest as today.
2. Keep one snapshot path. Separate stored definitions from observations for each service, including each entry in [managed services](../../../ki/service_builder.py#L329). Check inference, Storylight, ComfyUI, optional Learning, desktop apps and other snapshot inputs. Use narrow handling at the host boundary. Distinguish a valid empty result from a missing utility, permission failure or timeout. Avoid broad exception handlers or platform-wide OS switches. A failed probe must never imply a stopped service.
3. Retain useful metadata and conservative ownership fields on fallback. Use stable, safe reasons and escaped UI text. Check [row actions](../../../ki/web/app.js#L169) and individual service detail controls, including Learning restart. Avoid treating an embedded service as an unavailable external registration.
4. Check required capabilities again server-side before mutation. In particular, [generated service restart](../../../ki/service_builder.py#L385) must check the listener and launch capability before termination. Verify that a denied action leaves a running fixture intact. Keep real identity checks and control paths separate from dashboard fallback data. Never bypass sandboxing or affect installed services.
5. Share inference validation between Service and Desktop. Reject stale identity, unsuitable ownership and active inference before OpenCode starts or reads sessions. Release the queue lock for OpenCode I/O and validate again before mutation. Test both races and successful idle reuse with queued work.

## Verification

Use synthetic data, a fresh HOME, temporary storage and isolated loopback ports. Run from the checkout root before and after changes.

```sh
git status --short --branch
git rev-parse HEAD
uname -srm
python3 --version
node --version
HOME="$(mktemp -d)" python3 -B -m unittest discover -s tests -v
node --test tests/evaluation_scores.cjs
python3 scripts/check_specs.py
python3 scripts/check_specs.py --strict specs/changes/029-portable-dashboard
git diff --check
```

Run focused tests, any new Node checks and `node --check` for every edited script. On Linux, compare the complete run with [Cloud 01's 22 named cases](../028-portable-launcher-tests/evidence/2026-12-24-linux.md#linux-exclusions). That run passed 145 of 167. Its sample filter hardcodes counts. Discover the current set, include every new test and retain cases that now pass. Explain each remaining exclusion individually and report unexpected failures. No permanent skips or test runner substitutions.

Start a disposable instance with `HOME="$(mktemp -d)" python3 -B -m ki.server --home "$(mktemp -d)" --port 18767` if the port is free. Authenticate locally without logging the temporary key. Check both API routes and use a browser to inspect Overview, service details, saved work and unavailable actions. Exercise lifecycle requests only against synthetic fixtures with side effects intercepted. Stop only the disposable instance.

Record exact commands, status, versions, revision and counts for each host. On the Mac run the entire suite with loopback and sandbox permissions, including all 167 baseline cases and new tests. Confirm healthy Mac display and controls with fixtures. Keep unverified results pending.
