# iOS catalogue local QA

**Scope** — KI checkout on 2026-11-23. Synthetic records and an isolated KI store.

| Check | Result |
| --- | --- |
| IOS-CAT-01 | Storylight seed appears once, links to its Storylight project, and coexists with the service and tool catalogue. Creator JavaScript parsed successfully. |
| IOS-CAT-02 | HTTP requests require operator access. Fixture review, approval, build evidence and explicit publication passed. Publication retries returned the existing release. |
| IOS-CAT-03 | A second fixture release retained the earlier version and its original Git checkpoint. Both release records resolved. |
| IOS-CAT-04 | Pending device evidence, unresolved dependency pins and stale review requests blocked publication. |
| IOS-CAT-05 | Physical fixture install and upgrade pending. Xcode listed a paired iPhone with a disconnected tunnel. No valid local code-signing identity was available. |

Run `python3 -m unittest discover -s tests` from the KI checkout with loopback tests and the macOS sandbox runner available. Run `node --check ki/web/creator/app.js` to check the Creator client script. Browser interaction and physical installation are still pending.

Final run: 81 KI tests passed. The Storylight working-tree build receipt was accepted in an isolated catalogue as **QA pending** with no published release.
