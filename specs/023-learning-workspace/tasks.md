# Standalone KI Learning tasks

| Task | Deliverable and check | Acceptance |
| --- | --- | --- |
| 01 | Provision the Mac service checkout and versioned registration. Extract the app, store, course worker, and loopback browser workspace from the hub. Start it with temporary storage and test its operator session and readiness. | KL-03, KL-09, KL-13 |
| 02 | Integrate independent supervision and KI lifecycle controls. Test port conflict, failed readiness, release rollback, and restarts of KI and Learning in either order. | KL-09, KL-10, KL-12 |
| 03 | Wire the existing generation and correction pipeline to the KI inference queue. Verify adaptive intake, structured output, factual review and bounded repair, recovery after interrupted inference, and the first AI course. | KL-01, KL-02, KL-06, KL-08, KL-10 |
| 04 | Reuse package format 1 and phone endpoints on the standalone listener. Test real Swift decoding, private proxy scope, existing token validity, expired and revoked token rejection, and sync retry. | KL-04, KL-05, KL-07, KL-13 |
| 05 | Implement an idempotent library transfer. Rehearse browser outbox handling, preserved revisions and cursor, interrupted cutover, pre-write rollback, and preserving post-cutover writes during rollback. | KL-08, KL-11, KL-12 |
| 06 | Cut over the installed library and the existing Tailscale route. Verify the already-installed iPhone reconnects and resumes using its saved address and token. Verify the Mac entry point, catalog, and the old worker’s retirement. | KL-09, KL-10, KL-11, KL-12, KL-13 |
| 07 | Run physical iPhone acceptance for downloads, cold launch in airplane mode, VoiceOver, large text, reconnect, and issue correction. Record exact release and source revisions and check outcomes. | KL-01 through KL-13 |

See the [acceptance evidence](evidence/local-qa.md) for the installed baseline and the standalone release checks.

The Creator project adopts the registered standalone service, links its existing requirements, and records the project’s first version. See [Creator spec library checks](../025-creator-spec-library/spec.md).
