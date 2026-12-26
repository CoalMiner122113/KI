# Cloud 02 Linux baseline · 2026-12-26

Debian 13 x86_64, Python 3.12.14, Node v24.22.3. Cloud 01 at 6df2098262b7d8a8d1131ef6c8bf37827bab20c7. The isolated catalogue procedure in [Cloud 01](../../028-portable-launcher-tests/evidence/2026-12-24-linux.md#resolve-ownership) resolved service/ki to platform/ki, source workflow.

| Criteria | Command or check | Result |
| --- | --- | --- |
| PD-06 | `git status --short --branch` | 0. Branch work, only the untracked upload under attachments/. |
| PD-06 | `git rev-parse HEAD` and `git ls-remote origin refs/heads/main` | Both 0. Both matched the revision above. |
| PD-06 | `ls -l /usr/bin/sandbox-exec /usr/sbin/lsof /bin/launchctl` | 2. All three missing. |
| PD-01 | `python3 -B -m ki.server --home "$isolated_home" --port 18767` | HTML 200. Operator GET state and updates both 503. Stopped with SIGINT (−2). |
| PD-06 | `HOME="$(mktemp -d /workspace/scratch/pd/base.XXXXXX)" python3 -B -m unittest discover -s tests -v` | 1. 167 run, 145 passed, 8 failures, 14 errors, 0 skips. |
| PD-06 | `python3 scripts/check_specs.py` | 0. 0 errors, 70 warnings across 26 folders. |
