# Creator workspace acceptance

Verified on November 21, 2026 in the KI checkout on this Mac.

| Check | Evidence |
| --- | --- |
| KI regression suite | `python3 -m unittest discover -s tests` passed 25 tests with macOS sandbox and localhost access available. The Creator cases covered provisioning, duplicate requests, migration, draft specs, stale approvals, Git checkpoint recovery and failure, prototype target validation, and explicit build queueing. |
| Syntax | `python3 -m compileall -q ki` and Node syntax checks for both browser entry points returned exit 0. |
| Browser walkthrough | The KI Services entry opened a new Creator tab with an empty session and a local unlock screen. A fixture project showed the spec tree and stage views. A valid Mermaid diagram rendered, an invalid block retained its source, and a sandboxed prototype changed to its empty state. The unsent chat text survived changing stages. |
| Active local model | A disposable project used Qwen3-Coder-Next to propose an echo tool, draft tasks and review the plan. The operator approved the Markdown, prototype exception and tasks. QA created no builder job. Explicit Build ran the Tool Builder and checked the exact echo fixture. Publication produced version 1 and linked the checked implementation to its Git commit. |
| Installed workspace | KI's health response was ready. The installed Creator shell, browser script and authenticated projects endpoint responded. OpenCode was restored after the KI reload. |

The browser used temporary operator credentials and synthetic data. The full active-model walkthrough exercised the tool path. A full browser walkthrough of a service build and every migration and restart scenario was not performed.
