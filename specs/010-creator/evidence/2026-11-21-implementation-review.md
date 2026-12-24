# Creator implementation review

Model: qwen3-coder-next. Fresh local response.

Command: `python3 /tmp/ki-creator-implementation-review.py` from the KI workspace, exit 0.

1. **Git recovery in `checkpoint` fails on empty `expected`**  
   *Function*: `ki/creator_repo.py::checkpoint`  
   *Reproduction*: Call `checkpoint` with `expected=None` and `matched=False`.  
   *Effect*: `git(repo, "update-ref", "HEAD", current, expected or "0"*len(current))` passes `"0"*len(current)` as a 40-char string, but Git expects 40 hex chars; if `current` is shorter (e.g., 32-char short SHA), the ref update may succeed incorrectly or fail silently.  
   *Fix*: Replace `expected or "0"*len(current)` with `"0"*40` (Git’s null SHA is always 40 chars):  
   ```python
   git(repo, "update-ref", "HEAD", current, expected or "0"*40)
   ```

## Disposition

- **Unborn Git branch.** `git commit-tree` returns a full object ID. Keeping the length derived from that ID supports the repository's object format. Initial-branch approval passed in the disposable tests and the full local-model run.
- **Brief change during checkpoint.** Creator serializes catalog mutations with the project operation lock. The workspace checks the brief and spec files before checkpointing, compares the committed tree bytes, and rechecks the files at the end of checkpointing. Build preflight checks the approved bytes again.
- **Published legacy artifact.** The spec save path already rejected changes to published entries. An explicit early guard now also rejects the legacy conversion action before any file operations.

2. **Stale approvals not detected when brief changes**  
   *Function*: `ki/creator_workspace.py::review_spec`  
   *Reproduction*: Project brief revision changes after `item["review"]` is set but before `checkpoint` runs.  
   *Effect*: `review_spec` only checks `review["brief"] != project["brief"]["revision"]` *after* checkpoint; if brief changed mid-checkpoint, the commit proceeds with mismatched brief, leading to inconsistent state.  
   *Fix*: Move the brief revision check *before* calling `checkpoint`, and raise `Conflict` if mismatched:  
   ```python
   if item.get("review") and item["review"]["brief"] != project["brief"]["revision"]:
       raise Conflict("Approve the current brief and spec before continuing")
   ```

3. **Legacy compatibility: `materialize_legacy` ignores `delivery` state**  
   *Function*: `ki/creator_workspace.py::materialize_legacy`  
   *Reproduction*: Call `materialize_legacy` on an item with `item.get("delivery")` set (e.g., republished artifact).  
   *Effect*: It proceeds to overwrite files and revision history, violating the constraint that published artifacts must not be modified.  
   *Fix*: Add guard at start:  
   ```python
   if item.get("delivery"):
       raise Conflict("Cannot materialize a published artifact")
   ```
