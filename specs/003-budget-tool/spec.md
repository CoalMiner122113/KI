# Budget analysis

**Deferred pending Windows recovery.** Preserve the original custom interface as the design reference. After recovery, inspect its source, screens, import flow and reports with the owner before finalizing this provisional draft.

Proposed follow-on tool. The operator supplies a tailored summary of all financial accounts, monthly exports for main accounts, and quarterly exports for investment accounts. Keep source files inside Budget's KI working directory. The UI selects source documents, associates accounts and periods, previews parsing issues and shows which periods each analysis covers. The report layout and exact import formats await clarification.

| ID | Observable result |
| --- | --- |
| AC-201 | Load a synthetic account summary, two monthly exports and one quarterly investment export, associate each with its account and show source coverage. |
| AC-202 | Running the same version on the same inputs produces the same structured figures. Reimporting an identical file leaves totals unchanged. Distinguish dated balances from transaction flows. |
| AC-203 | Flag ambiguous account mappings, unsupported formats and missing periods. Show an investment balance’s actual as-of date when reporting between quarterly exports. |
| AC-204 | The UI and a local model can invoke the same calculation on the same snapshot and return identical figures, traceable to source records. |
| AC-205 | Calculation and source review work with inference offline. |
| AC-206 | Budget files stay within its workspace. Run logs and model card benchmarks exclude account contents by default. |

Before implementation, settle required reports, supported formats, cross-account transfers, overlapping exports, currency handling and retention against representative synthetic examples.
