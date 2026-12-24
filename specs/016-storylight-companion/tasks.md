# Storylight Companion tasks

The exporter and reader candidate are implemented in the checkout. See [local QA](evidence/local-qa.md) for the build results and remaining device checks.

| Order | Task | Acceptance |
| --- | --- | --- |
| 1 | Confirm product name/source and target iPhone. Inventory desktop dataset coverage and identifiers. Lock snapshot v1 with a synthetic golden package and future-alias, partial-preparation and update fixtures. | SL-IOS-02, SL-IOS-04, SL-IOS-05 |
| 2 | Build the Mac exporter and its book-menu action. Verify source consistency, chapter cutoff, valid coverage, project integrity and draft exclusion on fixtures. | SL-IOS-04, SL-IOS-05 |
| 3 | Build iPhone import, snapshot activation and removal, library grouping and local reading state. Exercise invalid packages, interrupted imports and replay. | SL-IOS-03, SL-IOS-04, SL-IOS-05 |
| 4 | Build World and Chapters, including alias search, links, source return and chapter-scoped visibility. Build the fixed two-pane chapter reader with scene navigation and the text toggle. Check accessible text, VoiceOver and offline relaunch. | SL-IOS-01, SL-IOS-02, SL-IOS-06, SL-IOS-08 |
| 5 | Run physical-device acceptance, pin the verified Mac dependency and attach build and QA evidence to the candidate. | SL-IOS-01 through SL-IOS-06, SL-IOS-08 |
| Follow-on review | Walk through the offline correction and image improvement proposals. Verify routing to the Mac scene and reference editors, changed image versions, shared reference scope and explicit publication. | SL-IOS-07, SL-IOS-09 |
| Reader and feedback revision | Export chapter text and scene descriptions, add chapter gestures and accessible controls, save suggestions locally, and support AirDrop file review through the Mac inbox. | SL-IOS-10 |
