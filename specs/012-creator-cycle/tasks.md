# Creator cycle tasks

| Task | Depends on | Work and evidence |
| --- | --- | --- |
| 1. Bind the spec review to a creation run | — | Record the exact reviewed revision and authorized delivery scope. Make approval idempotent and reject stale inputs. Keep older manual workflows accessible for existing in-flight work. CR-CYCLE-01, 03, 04 |
| 2. Orchestrate tasking, QA, build and delivery | 1 | Reuse the plan, build and publication validators. Persist every transition, attempt, and blocker. Repair a plan or candidate within one bounded loop while preserving the spec approval. CR-CYCLE-01, 02, 03, 06 |
| 3. Verify real integration separately | 1, 2 | Require an approved destination and pinned, verified bridge. Record an idempotency key before a live check. Reconcile uncertain writes by receipt and keep missing proof partial. Use a synthetic adapter in automated tests. CR-CYCLE-04, 05 |
| 4. Show the live cycle in Creator | 1, 2 | Make the timeline and node map inspectable at all screen sizes. Offer one approval in review, expose blockers and material changes, and retain stage detail links. CR-CYCLE-01, 02, 06, 07 |
| 5. Verify continuity | 1–4 | Exercise automatic delivery, bounded loops, stale scope, restart, and missing integration evidence. Run the regression suite and verify the installed workspace. CR-CYCLE-01–07 |
