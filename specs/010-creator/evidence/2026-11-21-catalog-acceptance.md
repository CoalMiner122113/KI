# Creator catalog acceptance

The KI regression suite passed all 33 tests on November 21, 2026.

| Check | Observed result |
| --- | --- |
| Shared tool versions | Two Creator projects pinned the same v1 tool. Refinement published v2 under the same ID. Both pins remained on v1 until an explicit upgrade changed one project. |
| Checkout and history | Refinement preserved files in an existing Git checkout and the prior tool draft. Changing the project root kept the artifact checkout registered at its original path. |
| Stale base | Publishing after a newer release was rejected. Refining the current base opened a new unapproved revision and retained the earlier spec. |
| Staging and deployment | A generated loopback service passed isolated lifecycle checks, published v2 while v1 remained selected, and ran v2 only after an explicit deployment. |
| Deployment failure | A synthetic port collision left the previous listener running. A synthetic readiness failure restored the previous release and its runtime settings. A pinned dependency reported a mismatch after another version was deployed. |
| Built-ins | Browsing the catalog and refining an installer-managed built-in did not probe lifecycle. A synthetic Storylight Git snapshot used the selected commit, and a Storylight tool used a synthetic HTTP response. |
