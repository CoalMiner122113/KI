# Starting observations · 31 December 2026 UTC

Preparation only. No implementation of UI-13 through UI-16 is claimed. A disposable local cloud branch fast-forwarded from the annotated Cloud 12 input 0ab00e79e5acbcded87f23443eaa85c221f0f7e5 to integrated main 5731f80374211a92c31a7ee66154db46e79ad85d. Mac Python 3.14.10, Chromium 151.0.7922.34, Node 24.24.0. PACKET is the extracted handoff outside Git.

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| UI-13, UI-14, UI-15, UI-16 | Clean synchronized root | `HOME="$(mktemp -d)" python3 -Bu "$PACKET/observe.py"` | Exit 0 for observation. Synthetic browser data only. No chat writes or external requests. Measurements below. |
| UI-13, UI-14, UI-15 | Same | `HOME="$(mktemp -d)" python3 -Bu scripts/check_interface.py` | Exit 0. Earlier UI and lock checks passed. |
| UI-16 | Same | `HOME="$(mktemp -d)" python3 -Bu scripts/check_opencode_recovery.py` | Exit 0. Stale controls, bounded retries, scope and pending writes passed. |
| UI-13, UI-14, UI-15, UI-16 | Same | `python3 -B scripts/check_platform_tests.py --previous "$PACKET/reference/cloud12-report.json"` | Exit 1 in the temporary browser environment. Three generated-service failures in both runs. Repeated with standard Mac Python, exit 0. All 201 passed in both runs with no exclusions. |
| UI-13, UI-14, UI-15, UI-16 | Same | `python3 -B "$PACKET/verify.py" --previous "$PACKET/reference/cloud12-report.json" --report "$REPORT"` | Exit 0. Clean Mac report, previous Linux digest, owner, source, annotated tag and test IDs verified. |

## Reproduction at 390 × 844

- UI-13. On direct entry the strip spanned x = 12–378. The active links started at x = 654 for Tools, 529 for Evaluations, 941 for Services and 431 for Models. Overview was visible. Root overflow was zero on all five.
- UI-14. A synthetic local GGUF with a missing runtime showed “Available” and “Runtime unavailable” together.
- UI-15. The banner counted five alerts and named three, with no remainder.
- UI-16. After a successful read then a simulated HTTP 503, the draft box spanned y = 878–964 at scroll position zero. The text survived and Deny was disabled. Preserve both behaviors.

The three failures under the temporary browser environment affected agent skills building a service and tool, staged service publication and project approval starting a loopback service. The interpreter environment differed between runs. The underlying cause was not isolated. Use standard Python for platform checks and a separate browser interpreter as needed. No expectations or exclusions changed. Linux must establish its own starting report. Never feed the all-pass Mac result into Linux as its predecessor.

## Packet rehearsal

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| UI-13, UI-14, UI-15, UI-16 | Clean synchronized root | `bash "$PACKET/check.sh" "$PACKET/reference/cloud12-report.json"` | Exit 0 with standard Mac Python and BROWSER_PYTHON set to the Playwright interpreter. Full and portable each passed 201 with zero exclusions. All six Node tests, JS syntax, both browser suites and observations passed. Global specs had zero errors and 70 existing warnings. Strict 030–033 had zero errors and zero warnings. |

The clean report hash was 46c706d5901c8e4db5a973bf8b8d1f29bd13f36170b4ebbbfa050a21b0ff1802. In another disposable copy the verifier separately rejected an untracked file, a mismatched result revision and a mismatched predecessor digest. No remote ref was updated.
