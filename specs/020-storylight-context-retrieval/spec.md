# Storylight context retrieval

**Status** — Deferred to [Enhance Storylight preprocessing](../../TODO.md#tools-and-workloads). The [companion follow-up](../021-storylight-companion-reading/spec.md) proceeds independently.

## Decision

Keep chapter summaries grounded in the complete chapter. For scene continuity, use exact entity IDs and chapter-scoped world state first. Prototype local passage search, then add semantic retrieval only if it finds useful evidence that the baseline misses or reduces end-to-end scene planning time at equivalent quality. Companion reference images, reader controls, and the summary toggle can proceed independently of that decision.

## Workflows

| Workflow | Required context | Role of search |
| --- | --- | --- |
| Generate or refresh a chapter recap | Full chapter in order, using bounded sections as needed. Reuse a completed summary with a matching source and generation configuration. | None for coverage. Every section contributes, including quiet events and reveals. |
| Choose which moments to illustrate | Current chapter and a source passage for each proposed scene. | Keep the existing chapter review so relevant moments can be found throughout the chapter. |
| Plan an illustration for a selected moment | Selected passage, known cast and item identities, and the applicable appearance and equipment state. | Retrieve a small number of supplemental passages for details such as a recurring place described earlier in different words. |
| Read a recap on iPhone | Recap from the imported snapshot at the reader’s spoiler limit. | Use the existing snapshot field. |

## Source and spoiler rules

- The Mac studio owns retrieval and the canonical book, world ledger, and assets. Store any index as rebuildable local data outside Git. KI can provide local inference. Snapshots carry reader-facing content through the existing export path.
- Give each indexed passage a library and book ID, chapter anchor and order, source locator, and source fingerprint. Apply library and chronology filters before ranking and verify each citation against its source before using results. Treat edits, deletes, and volume reordering as changes to retrieval eligibility. Fall back to source text and valid world state while the index rebuilds or is unavailable.
- Default to the active book. Allow prior-volume context only within the same collection and where volume order and entity mapping establish eligibility. Names alone are insufficient to link entities across volumes. For a selected scene, its source passage governs what happens. Earlier source passages can supply compatible continuity details. Guard against facts first revealed later in the same chapter when passage provenance supports that distinction. Omit supplemental facts with uncertain timing.
- Resolve reference image versions through Storylight’s existing approval, pin, and reveal rules. Passage similarity cannot assign or approve an image. Keep book and collection asset ownership in the companion export design.

## Acceptance

| ID | Check |
| --- | --- |
| SL-CTX-01 | A multi-section synthetic chapter includes a consequential event in a quiet section. Verify summary generation covers every section, a repeat reuses the completed recap, and a source edit invalidates it. |
| SL-CTX-02 | For a selected scene, retrieve exact alias and item matches and test a paraphrased detail from an earlier passage. Verify the quote resolves and the plan preserves the selected moment and current gear. |
| SL-CTX-03 | Test a later alias, a later-in-chapter change, a future volume, a same-name character in another collection, and stale or deleted sources. Verify ineligible material reaches neither planner input nor the resulting plan. Confirm normal planning still works with the index unavailable. |
| SL-CTX-04 | Run the current planner, a local keyword baseline, and hybrid keyword plus embedding retrieval against the same synthetic scenes. Hold the model and prompt budget constant. Record evidence hit rate, unsupported scene details, spoiler violations, input tokens, lookup and end-to-end latency, and index build and update cost. Keep the simpler approach unless hybrid retrieval improves evidence coverage or end-to-end latency with equivalent grounding and zero spoiler violations. |
