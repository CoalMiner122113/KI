# Pre-implementation QA

- Spec approval establishes the authorization boundary. Machine-generated task plans still receive their own immutable checkpoint and QA result. Replacing a plan within scope does not grant a different permission or change a dependency.
- Persist a scheduled stage before doing work. A restart can reuse the run key and publication receipt. A live operation needs a durable intent and receipt reconciliation because an HTTP timeout does not prove the write failed.
- A synthetic check cannot satisfy a real integration criterion. The worker must validate bridge identity, version, target and receipt. Use a simulated bridge for automated coverage and keep live macOS permissions as an operator responsibility.
- Do not merge an externally edited contract or silently generate a published replacement to keep a run moving. Show a review or blocked transition with a reason.
- Keep new creation controls separate from prior manual workflows while making the approved automated cycle the default for new work. Navigation and node inspection must have no side effects.

## Implementation QA

| Acceptance | Evidence |
| --- | --- |
| CR-CYCLE-01 | A disposable WebKit workspace took one spec approval through tasking, plan QA, fixture checks and publication. The delivery view opened the same published version. |
| CR-CYCLE-02 | The regression test forced QA to return to Task and forced a failed fixture to return to Build. Both attempts stayed visible under the original approval. |
| CR-CYCLE-03 | A plan QA finding that required a new pin returned to Spec review and queued no build. The proposal editor shows changed requirements, contract, criteria, pins and prototype alongside the previous revision. |
| CR-CYCLE-04 | After an interrupted Calendar write, a new worker loaded the saved operation and requested its receipt using the same key. The run sent one write. Duplicate approval also produced one catalog version. |
| CR-CYCLE-05 | The isolated example left integration evidence pending. The bridge adapter rejected a simulated receipt. Live event creation still requires a real bridge release, macOS access and a reviewed test calendar. |
| CR-CYCLE-06 | The worker gives plan QA and candidate repair one automatic retry each. A failed step has a durable reason, attempt history and next action. |
| CR-CYCLE-07 | WebKit at 390 pixels rendered the map and the QA loop without horizontal page overflow. The focused node retained focus as the run progressed, and the delivery node opened the release details. |

Automation runs are bound to individual artifact revisions. A dependent artifact still needs an exact published dependency version at approval. Resolving the output of an unpublished sibling artifact within a shared review remains follow-up work. The browser and bridge checks used isolated fixtures. Installation into the running KI service is a separate deployment action.
