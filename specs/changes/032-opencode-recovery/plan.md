# Implementation boundaries

Read AGENTS.md, README.md, specs/SESSION.md, specs/PROCESS.md, ki/ownership.json, the 030 and 031 change records, this change and its evidence. Resolve service/ki with ki.ownership.resolve. The accepted KI snapshot is the control. Work only on the approved cloud branch.

## What the current code does

In ki/web/app.js, openCodePage renders project context and the composer. refreshOpenCode listens for events and polls chat/session. The catch block disables Send and Cancel while earlier permission and question buttons may remain actionable. The lastRequests cache skips rendering unchanged requests, so also test recovery when the same request survives. A failure must not leave a still-valid control permanently disabled. api already attaches response status to JSON errors and handles 401. Keep its non-chat callers unchanged. handleOpenCode, the shared click handler and composer submission all affect pending writes. Check late completions as carefully as late reads.

Read ki/server.py and ki/chat.py for the existing contract. The observed Mac 503s were session reads. The cause of slow startup is unproven. Do not increase the server timeout, add a server retry, start OpenCode or change action semantics. Use scripts/check_interface.py and its authenticated, loopback-only fixture. Intercept every chat route, including events. Unexpected writes must fail the test. No live folders, models, external traffic or working credentials.

## Suggested behavior

- Model a current session by route generation, resolved workspace, Creator context when present and session ID. Only the current scope may update its controls or drafts. Keep the last good transcript readable. Give a concise status in the existing live region. Avoid repeated announcements, layout movement or taking focus on each poll.
- Retry only session GETs for transient transport errors, timeouts or 502/503/504. As a default use five automatic retries after the initial failure, spaced at 1, 2, 4, 8 and 8 seconds. Set a finite per-read timeout and document it. Allow an equivalent tested bound that covers four consecutive 503s. Stop after exhaustion until explicit read-only retry. Do not automatically retry 4xx. A 401 must use normal browser authentication. Treat navigation aborts as cancellation.
- Maintain at most one client snapshot request in flight per active view. Event bursts must not bypass backoff or wake stopped work. Hide or suspend background polling in a hidden tab. A dropped stream must still allow polling. On exit cancel timers and release resources. Verify old responses cannot replace a new view.
- Keep existing session-scoped drafts usable. On successful submission clear only the submitted, unchanged draft in its original scope. On an ambiguous outcome explain that the request might have succeeded and invite inspection before resubmitting. Never claim exactly-once server execution. A browser can prove how many sends it attempted.
- Use deterministic fixture responses, controlled timers where helpful and observable assertions. A realistic test must also run with actual browser events. Cover 1212 × 799 and 390 × 844, keyboard, dark mode and reduced motion without page errors. Avoid brittle checks of exact copy. Preserve prior tests.

## Scope

Allowed edits are OpenCode-specific sections of ki/web/app.js and ki/web/style.css, the relevant README.md guidance, scripts/check_interface.py, optional scripts/check_opencode_recovery.py and tests/test_opencode_recovery.py, and this change directory. Prefer the existing browser harness. Any optional test must run in its documented environment. Keep Playwright optional for Python discovery. Preserve the approved spec. No new runtime dependencies, backend changes, global retry policy, manifest edits, CI or deployment changes. Escalate a concrete contract gap with a minimal reproducer.
