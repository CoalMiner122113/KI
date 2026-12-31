# Ordered tasks for an approved Cloud 03 run

1. Check the source, scope, explicit approval and digests in the handoff. Resolve ownership, record a clean baseline and run full discovery before any implementation edits (PT-01, PT-02).
2. Add deterministic fixtures for the comparison rules and failure modes. Exercise them, then rerun full discovery and retain both results (PT-02, PT-03).
3. Implement ID accounting and chronological comparisons. Check observed additions, recovery and regressions after each increment (PT-02, PT-03).
4. Verify causes, select the portable set and reconcile the rerun. Include evidence for every exclusion and every unresolved failure. Keep the Mac path unfiltered (PT-04).
5. Run the Node suite, global and strict spec checks and diff checks. Verify a complete diff against the synchronized base. Push tested increments to cloud and report exact IDs, dated evidence and remaining native checks (PT-05).
6. Pin one candidate. Record the Mac run on the integrated result including any corrections. Publish main and tag the input after success. Verify synchronization in the next cloud session (PT-05).

See [Linux evidence](evidence/2026-12-26-linux.md) for steps 1–5. See [Mac integration evidence](evidence/2026-12-31-mac.md) for step 6. The next cloud session must incorporate main and rerun the platform checks.
