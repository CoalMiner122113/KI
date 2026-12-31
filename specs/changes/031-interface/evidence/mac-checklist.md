# Mac integration checklist

See the [Mac review and UI-07 correction](2026-12-31-mac.md). Signed iPhone testing was deferred by the operator. The Mac session owns integration, acceptance tagging and any later rollout. Record the cloud tip, local revision and installed service versions separately. Use a clean worktree at the candidate. Preserve any unrelated local edits.

1. Fetch main and cloud. Inspect the range from the last Mac-accepted work. If main has moved, reconcile it with the candidate and repeat verification on that result.
2. Run `python3 -m unittest discover -s tests` including the sandbox and listener cases. Run `node --test tests/evaluation_scores.cjs` and the strict change check. Run `python3 -B scripts/check_interface.py` if Python Playwright and Chromium are available. This script uses synthetic data, temporary Git repositories and a disposable home.
3. Check the following paths in Safari and the normal Mac browser. Keep real service ports, devices, keys, private projects, model data and release actions out of isolated fixture tests. Use controlled test services for lifecycle checks. Record only sanitized outcomes.

| Check | Mac acceptance scope |
| --- | --- |
| UI-04 | Verify launcher sign-in, deep links and lock across hub and Creator. Try field focus, keyboard Back, narrow windows, dark mode and reduced motion. Inspect Xcode and VS Code. Check denied and stale probes. Compare KI-owned, unknown and external listeners. Verify Desktop stale reuse, stale takeover and valid reuse. Confirm a foreign listener cannot be stopped or restarted by KI. |
| UI-05 | Run an isolated published version and a different draft in the Mac sandbox. Verify sample mismatch, permission changes, sensitive payload handling, version rollback and failure retry. Exercise pause, missed runs and a real scheduled run. Verify local dates and original version after promotion. |
| UI-06 | Use a disposable Creator checkout to verify project stages, read-only archives, source identity, revision conflict, comparison, chat and explicit queue approval. Check catalog versions against checkpoints and installations. Check signed device QA evidence separately. |
| UI-07 | Verify discovery and relinking with local files. Compare preview with saved profiles and effective context. Check installed runtimes, external endpoints, pinned trial comparisons, holdouts, consent, pause and Creator assignment propagation. Avoid billable review during inspection. |
| UI-08 | Verify a live OpenCode session, permission denial and return to the same folder and revision. Test the independently installed Learning service and its handoff with pending activity. Verify each private proxy, one-time enrollment, cross-scope denial, expiry and revocation using disposable devices. |

After acceptance, record any fixes on main and mark the exact cloud commit tested. Keep the installed copy and independent service releases separate from the source merge.
