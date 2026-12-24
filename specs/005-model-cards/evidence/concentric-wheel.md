# Inference wheel · December 11, 2026

Verified against KI source based on `275ec69` with the existing working-tree changes. WebKit used an isolated Mac hub with a simulated managed service, seven available test models, one missing artifact and a synthetic external model list.

| Criterion | Check | Result |
| --- | --- | --- |
| MC-06 | Navigate the runtime and model rings, change a model with Enter, paginate, and edit the detailed model field. | Ring selection and detailed settings stayed synchronized. Only available local artifacts appeared. Switching to an external runtime showed its own advertised models. |
| MC-06 | Start, stop and restart the simulated managed service. Switch to a custom endpoint without a model list. | The center reported the endpoint, observed state, loaded or profile context and applicable actions. External runtimes offered discovery and retained external lifecycle ownership. |
| MC-06 | Inspect WebKit screenshots at 1340 and 390 viewport pixels. | The endpoint, context and controls fit the center. The inventory moved below the wheel at the narrow width. |
