# Fresh local plan review

Model: qwen3-coder-next

Command: `python3 /tmp/ki-creator-workspace-plan-qa.py`

Working directory: `$HOME/Documents/ChatGPT/KI`

Exit status: 0

Scope: initial spec, plan and task backlog before review corrections. No implementation ran.

Here are four concise, high-severity findings from your spec and task plan review:

---

### **1. SessionStorage Key Isolation Across Tabs (Blocker)**  
**Severity:** Critical  
**Affected Task:** T01  
**Trigger:** New-tab opener isolation + sessionStorage-based auth  
**Finding:** The spec assumes new tabs inherit auth via `sessionStorage`, but browsers isolate `sessionStorage` per tab. A new tab opened via `window.open()` (even same-origin) starts with empty `sessionStorage`.  
**Suggested Verification:** Confirm the “reuse authenticated tab” logic handles the *absence* of a session key in the new tab—i.e., it redirects to unlock *before* restoring the route, and does not assume pre-existing credentials.

---

### **2. Old `approve` Action Bypasses New Gates (Contradiction)**  
**Severity:** High  
**Affected Task:** T06  
**Trigger:** “Compatibility API rejects old approve-to-build requests” vs. “passing QA immediately queues a builder”  
**Finding:** The *existing* `approve` action (which starts QA and queues builder) conflicts with the new flow where **QA never enqueues a build** and **Build is explicit**. The spec says old routes are rejected, but the *implementation plan* doesn’t clarify how legacy `approve` calls are intercepted or whether the old API endpoint is deprecated or remapped.  
**Suggested Verification:** Ensure the old `POST /api/v1/creator/projects/:id/approve` either (a) returns `410 Gone`, or (b) internally triggers the new `task → approve → qa → build` sequence—not direct builder queuing.

---

### **3. Revision-Bound Gates Lack Concurrency Safeguards (Gap)**  
**Severity:** Medium  
**Affected Tasks:** T05, T06  
**Trigger:** “Approval binds spec/prototype/plan tuple” + “tuple edit invalidates approval/QA”  
**Finding:** No mechanism is specified to prevent concurrent edits or approvals of the *same* revision (e.g., two operators approving the same plan simultaneously). SQLite’s row-level locking won’t prevent logical race conditions in approval state.  
**Suggested Verification:** Confirm the approval endpoint uses revision IDs in conditional writes (e.g., `WHERE revision_id = ? AND approval_id IS NULL`) and rejects stale approvals with `409 Conflict`.

---

### **4. Prototype Isolation May Leak Network Access (Risk)**  
**Severity:** Medium  
**Affected Task:** T04  
**Trigger:** “Sandboxed opaque origin… blocks network access and top-level navigation”  
**Finding:** Mermaid rendering and prototype previews may trigger external resource loads (e.g., fonts, CDN assets) if not strictly pinned/bundled. The spec says “disable remote resources,” but doesn’t enforce it at the *rendering* layer (e.g., via CSP or iframe sandbox attributes).  
**Suggested Verification:** Validate that prototype previews (even with valid Mermaid) do not emit network requests beyond the local catalog, and that `Content-Security-Policy` is set to `default-src 'none'` or equivalent.

--- 

Let me know if you’d like deeper analysis on any single finding.
