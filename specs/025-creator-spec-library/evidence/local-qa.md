# Spec library verification

Verified on November 28, 2026. The installed KI changes and companion build came from the KI working tree based on `275ec691bbe35b45346f0e8e2322747c4e8ad977`.

| Check | Result |
| --- | --- |
| CL-01 | The installed hub returned Learning’s project requirements, the standalone v1 service spec and the associated iOS draft. Learning’s service remained healthy. Its runtime source is `ba1b5c2d2ff01e2e40b1b64ae8cf345a0dd48629`. A separate project checkpoint at `fe1a0bb3e2f09053bb9cbc3f8e28d66e5ca12a62` records the project spec and v1 pin. The checked-in brief was preserved. |
| CL-02 | WebKit showed one tool row, separate service and tool groups, and a picker that opened published v2 by default and switched to v1. The project remained pinned to v1. |
| CL-03 | WebKit opened an earlier draft and the exact older checkpoint Markdown and pins. The test suite verified checkpoint ordering, read-only lookup and earlier manifest retention. |
| CL-04 | Device API tests covered grouped metadata, the latest entries for older clients, revision lookup and feedback receipts. Creator Companion 0.1.0 (build 2) built for the simulator and physical devices and signed successfully with Xcode 27.2. After the iPhone 15 Pro reconnected, build 2 installed over the existing app. The device inventory confirmed version 0.1.0 (build 2). The on-device version picker was not exercised. |

All 97 KI regression tests passed. The three project-version tests passed again after extending the Learning fixture to exercise an existing checkout brief. Node syntax and Git whitespace checks passed.

CL-05. On December 3, 2026, WebKit collapsed and reopened a synthetic Creator project folder, selected Project brief and verified the selected file in the navigation rail.
