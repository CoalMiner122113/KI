# Mac acceptance for 030-platform-testing

[Mac integration evidence](2026-12-31-mac.md) covers Cloud 03–08. The Mac owns integration, native acceptance and the main branch.

1. Fetch both branches. Record the existing main commit B and the exact cloud input C from the Linux handoff. Check ownership and review the diff. Use an isolated checkout of B. Merge C with history intact. Later commits on cloud wait for another cycle.
2. Run these checks on the integrated source with native utilities, loopback access and executable temporary storage. Use disposable services and synthetic fixtures. Leave the installed hub untouched.

```sh
git status --short --branch
git rev-parse HEAD
sw_vers
python3 --version
node --version
HOME="$(mktemp -d)" PYTHON_COLORS=0 python3 -B -m unittest discover -s tests -v
node --test tests/evaluation_scores.cjs
python3 scripts/check_specs.py
python3 scripts/check_specs.py --strict specs/changes/030-platform-testing
git diff --check
```

3. Check every original ID, every new platform test and all 22 [historical Linux nonpasses](../../029-portable-dashboard/evidence/2026-12-26-linux.md#linux-exclusions). Require full native success without filters, including sandbox, network permission and listener checks. Account for additions if main has advanced.
4. Record any fixes and regression tests on the integration branch and repeat the checks against the final clean commit M. Verify B and C are ancestors of M. Rebuild and retest if main moved. If verification fails, leave main and tags untouched.
5. On acceptance the Mac publishes M and an annotated `ki/mac-accepted/<full-C-sha>` tag pointing to C. Include B, M, any fixes and the native evidence reference. Verify the remote result. The next cloud session merges main, verifies ancestry and reruns the checks before developing further.
