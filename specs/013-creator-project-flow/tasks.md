# Tasks and pre-implementation QA

1. Store an immutable project-spec revision and stable component identities. Validate artifact contracts and dependencies before approval.
2. Bind one approval to a digest and Git checkpoint. Reuse Creator's checked child pipeline and advance only from durable receipts.
3. Replace the default stage controls with a project reader, a main review action, and a progress and evidence panel.
4. Add an idempotent archive and reset operation. Validate Test using a new checkout and retain the existing project.
5. Test redraft identity, stale approval, planned dependency ordering, failure continuity, and reset.

Pre-implementation QA covers stale reads, duplicate requests, cycles in the dependency graph, process interruption between components, first-launch service ownership, and Git edits outside Creator. Generated sources and test writes remain bounded by the existing KI validators. A Calendar-specific host connector still requires its own runtime implementation and macOS access.

## Implementation QA

| Scenario | Evidence |
| --- | --- |
| Intake and review | A disposable project drafted and published an echo tool with Qwen3 Coder Next after one approval. |
| Stable redraft | The browser kept the same project-spec address through two drafts. Backend tests rejected a replacement component ID and stale approval. A revised blocked component kept its ID and revision history. |
| Dependency delivery | Integration tests built a dependency first, published its consumer with the exact version pin, and executed the published consumer with a different input. A separate test built and started an approved loopback service. |
| Progress | WebKit at 390 pixels showed the Plan QA → Task retry and the final delivery without manual stage controls or horizontal overflow. |
| Reset | The archive test kept the old checkout and draft, created a distinct empty checkout, and returned the same replacement on retry. |

A project run can reuse published pins and build new generated components. Editing the implementation of an already-published component still uses its catalog refinement workflow. Calendar-specific host access requires a compatible bridge adapter and macOS permission. The tests used harmless echo tools and isolated loopback services.

## Native Calendar adapter QA

Creator builds a fixed Swift EventKit app from the KI checkout for a reviewed native bridge component. It compiles and signs the app, validates timed, all-day and recurring payloads offline, and checks the private loopback listener before registering a service release. The published bridge authenticates event operations and preserves pending receipts so an uncertain result cannot send the same request twice.

Calendar access and live test authorization are separate checkpoints. The operator can grant macOS access from the project, then select a writable calendar, date and time zone. Creator previews three exact writes, including the bounded recurrence, before asking for authorization. It records a receipt per approved event and carries the checked bridge version into the published tool.

The temporary native smoke test exercised compilation, app launch through LaunchServices, loopback service registration and authenticated receipt lookup without a Calendar account or event write.
