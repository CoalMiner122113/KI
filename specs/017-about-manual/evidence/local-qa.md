# About & Manual verification

**Scope** — Local KI working tree, approved Creator requirements revision `83deca7a7d80480e8f6b6b83ac75ce99`.

| Area | Result |
| --- | --- |
| Manual navigation | A 390-point WebKit window verified all four sections, direct Creator and catalogue links, the Creator return link, and the manual's instructions for updating a saved revision. |
| Directory metadata | Isolated HTTP checks verified operator authorization and the configured Creator root. A fixture project verified the exact checkout path, project selection across reload, and Copy path feedback in WebKit with a fixture clipboard. The live endpoint recognized the installed KI source checkout. |
| Service independence | The isolated manual served its navigation and directory information without starting any KI-managed model or app service. |
| Local regression | All 86 tests passed in `python3 -m unittest discover -s tests`. `node --check` passed for both edited browser scripts. |
| Creator tasking | The approved revision resumed using Qwen3 Coder Next with 32,768 context tokens. Creator produced tasks and reached plan QA. A concurrent Git index lock interrupted the next plan checkpoint. The recovery path rechecked the approved scope and resumed the same saved plan after the lock cleared. |
| Spec clarification | Plan QA requested an explicit boundary for the directory view. Revision `5ed0d479774f462dab50e41681920856` records the existing authenticated metadata endpoint, allowed checkout locations, and missing-path behavior. |
| Creator result | The clarified revision passed task generation. Coder Next's plan QA exhausted its retries and blocked the cycle, citing Creator, installer, and repository capabilities. The [KI API contract](../../004-hub/api.md#about--manual) now documents the endpoint. The local installation and WebKit verification did not depend on passing the model gate. |

The manual is installed in the local KI application. Creator's publication state is separate from the live local install.

## Creator navigation and OpenCode recovery

On 2026-11-24, the live Creator API resolved revision `5ed0d479774f462dab50e41681920856` to `specs/service-ki.md` in the owning KI checkout. A WebKit fixture verified that the component group opens by default and that **Open in OpenCode** carries the owning checkout, project ID and selected revision.

The active llama.cpp context was 8,192 tokens when it rejected OpenCode requests containing more than 10,000 tokens. Restarting the same KI-managed model with a 32,768-token context restored a read-only OpenCode Plan turn scoped to the approved revision. The inference regression check covers preservation of the backend's HTTP status and error message.
