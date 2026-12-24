# Implementation tasks

| Task | Depends on | Work and evidence |
| --- | --- | --- |
| 1. Preserve approved input and generation protocol | — | Stage the approved builder packet with the queued run. Request a source-only JSON envelope and validate compile and entry point. Replay the observed failures. CB-01 |
| 2. Add repair and attempt evidence | 1 | Retain safe attempt metadata and permit one repair with a concrete error. Verify repeated errors stop and recoverable errors proceed. CB-02 |
| 3. Route checkout recovery through Creator | 1 | Expose a scoped staging location and explicit first import. Check source with the same contract and synthetic fixture. Verify stale approvals and unexpected files are refused. CB-03 |
| 4. Budget model context | 1 | Resolve active and native limits, count rendered prompts, reserve output, pass limits to OpenCode, and record budget in evidence. Verify an oversized prompt is blocked before inference. CB-04 |
| 5. Give each stage a focused context | 1, 3 | Supply contract, criteria, capabilities, and current failure to the agents that need them. Keep review, retry, and import explicit. CB-05 |
| 6. Gate host integration plans | 3 | Block the known Calendar/Apple Events plan when its integration is undeclared. Exercise a synthetic fixture independently of live permissions. CB-06 |
| 7. Exercise the integrated flow | 1–6 | Run regression tests and an installed synthetic delivery with evidence for the context limit, generation, and repair. |
