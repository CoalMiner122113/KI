# Savour in KI

036-savour · platform/ki · Operator approved 2027-01-02 UTC with read-only MCP and iPhone access

Targets are `service/savour`, `ios-app/savour-companion`, `service/ki` and `service/creator`.

Keep one personal recipe library on the Mac. The cook edits it in Savour from KI, browses it on iPhone and can give an MCP client access to the same recipes. The original Sites demo and its hosted library remain separate and unchanged.

| ID | Acceptance | Verification |
| --- | --- | --- |
| SV-01 | Open Savour from KI Services. Preserve the demo's starter recipes, Mac editor, photos, cookbooks, search, favorites and portion scaling. Changes persist locally and stale saves fail safely. | Exercise the browser and isolated storage with synthetic edits and a stale revision. |
| SV-02 | Enroll a read-only iPhone from the Mac. Search, open a recipe, scale ingredients and follow steps offline after a successful refresh. A failed refresh preserves the previous copy. | Check the private API, Swift reader and offline data with a shared fixture. Build the app for the simulator. |
| SV-03 | Give KI's agent or another MCP client read access to that library. Discover tools, search, list cookbooks, read serving preferences and get a recipe scaled for the requested portions. Document the connection and ChatGPT hosting boundary. | Exercise MCP initialization, discovery and calls against a recipe saved through the Mac interface. |
| SV-04 | Use separate, revocable phone and MCP credentials. Neither can administer KI or edit recipes. Reject missing, expired, revoked and wrong-scope credentials. | Exercise authorization on all three surfaces using isolated listeners. |
| SV-05 | Register service and iOS source ownership and a draft companion in KI. Trace every requirement through tasks and dated evidence with exact source revisions. | Resolve owners, check the catalogue, run KI tests, browser checks and strict spec validation. |

Source delivery covers isolated verification. Deployment, publication, device signing and installation, enabling a cloud connection and importing personal recipes are separate operator actions.
