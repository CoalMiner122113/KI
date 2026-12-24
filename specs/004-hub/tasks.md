# First-pass tasks

1. Persist definitions, versions, runs, schedules and recovery state (HUB-01, 04, 05, 17).
2. Manage llama.cpp ownership, conflicts, readiness and startup (HUB-02, 03, 09, 14, 16).
3. Expose the compatible inference endpoint and FIFO queue (HUB-12, 13, 15).
4. Execute versioned Python tools in isolated workspaces and verify parity (HUB-06, 07, 10, 18).
5. Build the operator UI, model cards and local JSON API (HUB-08, 11).
6. Exercise the release through normal entry points and record remaining manual checks.

## Implementation status

Tasks 1–5 have implementations in the installed first pass. Task 6 has automated and live verification evidence. Physical session transitions and remaining operational acceptance checks are itemized in the [review](review.md).
