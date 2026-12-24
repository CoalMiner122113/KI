# Fresh local plan review

Model: qwen3-coder-next

Command: `python3 /tmp/ki-creator-repo-plan-qa.py`

Working directory: `$HOME/Documents/ChatGPT/KI`

Exit status: 0

Scope: repository requirements and reconciled Creator task backlog. No implementation ran.

**QA Pass Summary**

**Blockers (concrete, not yet covered):**  
- **T00 Git checkpoint integrity**: No recovery path for failed commits (e.g., concurrent edits, interrupted commit) is defined beyond “visible conflict”. *Task: T00. Acceptance: A failed commit leaves the index unchanged, shows the error, and does not record a checkpoint; a restart reuses the pending receipt.*  
- **T06 Unrelated staged edits**: No explicit check that non-checkpoint files remain unstaged. *Task: T05/T06. Acceptance: Staging is scoped to approved paths only; `git status` shows unrelated changes untouched.*  
- **T07 CR-UI-07/08 mapping**: CR-UI-07 (collision-safe repos) and CR-UI-08 (external edit → new approval) lack dedicated regression tests. *Task: T07. Acceptance: Two projects with same name get distinct slugs; editing `specs/` externally triggers a conflict on build unless a new revision is approved.*

**Already-covered concerns:**  
- sessionStorage isolation → handled by T01 (new-tab unlock + route restoration).  
- QA→builder queue separation → covered in T05/T06 (QA never enqueues; only Build does).  
- Catalog immutability vs. Git mutability → addressed in T06 (catalog records commit + digest; working tree changes require new approval).  
- Migration of existing projects → in T00 (explicit migration, no silent move).  
- Prototype sandboxing → in T04 (no network, no credentials, declarative only).

**Runtime evidence still required:**  
- Git commit receipts validated against staged file digests.  
- External edit → conflict detection on build preflight.  
- Restart recovery of pending operation receipts (no duplicate jobs).  
- Browser walkthrough with disposable catalog showing full pipeline from idea to checked candidate.

**Verdict:** Acceptable pending T00/T05/T07 fixes above.
