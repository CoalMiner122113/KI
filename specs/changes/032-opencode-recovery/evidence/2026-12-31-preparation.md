# Starting observations for the proposed queue

31 December 2026 UTC. This is preparation evidence only. No OC-09 through OC-12 implementation or acceptance has taken place.

The accepted cloud input was `a334247242499d2bd019bf6f528153017adb8f63`. Its annotated acceptance tag identifies integrated main `e2e1825b3d894d0cef0b6a02ff400919acec122d`. The prior [Mac evidence](https://github.com/CoalMiner122113/KI/blob/e2e1825b3d894d0cef0b6a02ff400919acec122d/specs/changes/031-interface/evidence/2026-12-31-mac.md) recorded four transient HTTP 503 responses before recovery with a disposable real agent. That observation did not establish the cause of server latency.

In a disposable Git checkout on macOS 27.2.1 arm64 with Python 3.14.10, Chromium 151.0.7922.34 and synthetic browser traffic, the accepted code exhibited the following behavior. PACKET denotes the extracted handoff outside Git.

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| OC-09, OC-10 | Synchronized cloud checkout | `HOME="$(mktemp -d)" python3 -B "$PACKET/observe.py"` | Exit 0 for the observation. During 503 the previous Deny action remained enabled and Send was disabled. After four failures the draft persisted and the stale request disappeared. A 400 was followed by another snapshot read. No chat writes occurred. |
| OC-12 | Synchronized cloud checkout | `python3 -B scripts/check_platform_tests.py` | Exit 0 on Mac. Both full and portable processes passed 201 tests, with zero exclusions. A fresh Linux baseline remains necessary. |
| OC-12 | Synchronized cloud checkout | `python3 -B "$PACKET/verify.py" --report "$REPORT"` | Exit 0. Confirmed the starting source, tag, ownership, clean report and all 201 accepted IDs. |

No live OpenCode server, credentials, projects or model calls were needed for the synthetic observation. Record new evidence on Linux for every delivered criterion, including OC-11.
