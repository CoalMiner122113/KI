# Ordered work queue

Use separate tested increments. Finish shared prerequisites before coding. Keep every earlier acceptance check running on later increments. If an item already passes, prove it and avoid gratuitous edits. Stop at the end of Cloud 12.

1. **Cloud 09 · OC-09**. Run the synchronized baseline. Reproduce the stale Deny action and record the existing successful draft recovery. Add failing browser assertions before correcting the UI. Check stale and fresh controls for both retained and removed requests.
2. **Cloud 10 · OC-10**. Bound snapshot recovery and timer lifetime. Check request counts, event bursts, dropped streams, navigation, hidden tabs, scope and auth. Include an explicit, accessible read-only retry after exhaustion.
3. **Cloud 11 · OC-11**. Exercise pending and ambiguous writes with the same fixtures. Guard duplicate dispatch and late completions. Preserve newer edits and server-side authority. Test explicit retry and unrelated actions independently.
4. **Cloud 12 · OC-12**. Integrate the regression scenarios, check accessible presentation and document operator recovery. Rerun all gates on the clean final commit. Provide sanitized evidence for each criterion. Return the exact published SHA and remaining Mac checks.
