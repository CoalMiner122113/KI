# The agent change procedure

One ordered procedure for any change to this workspace, by a human or an agent. Read the owning checkout's `AGENTS.md` first; it overrides nothing here but adds detail.

## Before changing anything

1. **Resolve.** Name the owning checkout from `ki/ownership.json` or the root `AGENTS.md` router. If a component resolves to two homes, stop and ask.
2. **Baseline.** In every affected checkout run `git status --short --branch` and record the output. Uncommitted work is the operator's; never revert, stash or restage it.
3. **Read.** The spec folder's `spec.md`, `tasks.md`, `evidence/`, and any `specs/changes/<change-id>/` home. If no spec covers the change, scaffold `specs/NNN-slug/` from `specs/_templates/` and get operator approval of the acceptance table before implementing.

## Implementing

4. **Implement** following existing patterns in the owning checkout. Prefer the smallest change that satisfies the acceptance table.

## Proving it

5. **Verify** with the matrix below. Use temporary homes and isolated ports for anything that starts services.

   | Component | Command |
   | --- | --- |
   | KI Python | `python3 -m unittest discover -s tests` from the platform/ki root |
   | KI web scripts | `node --check` on each edited script |
   | Storylight Python | its test suite plus `node --test audiobook-studio/test_world_visibility.cjs` |
   | Traceability | `python3 scripts/check_specs.py --strict specs/<this-change>` |
   | Isolated KI instance | `python3 -m ki.server --home "$(mktemp -d)" --port 18767` — never operate live service ports from it |

6. **Evidence.** Append a dated file under `evidence/` using the evidence template: one row per command, exact command, exit status, observed result, and source revisions. No secrets, no real user data.

## Handing off

7. **Handoff.** Report the criteria proven, the evidence path, and any criterion not proven. Commit only when explicitly asked; a commit message cites the change ID. Deployment, publication and service restart are separate operator actions — propose them, never perform them.

Standing rules: a source edit approves nothing; scope outside the acceptance table returns as a proposed spec revision, not code; when a step is impossible, stop and report rather than improvise.
