# Agent-traceable spec-driven development

Every change a coding agent makes is discoverable from the workspace root, scaffolded from templates, executed by a written procedure, and machine-checked: each acceptance criterion links to a task, to evidence, and to recorded source revisions.

| ID | Acceptance | Verification |
| --- | --- | --- |
| SDD-01 | An agent landing at the workspace root finds a router naming each checkout, its owner doc, its spec home, and its verify commands. Existing checkouts keep their own guides. | Read root `AGENTS.md`; paths resolve. |
| SDD-02 | `specs/_templates/` provides spec, plan, tasks, evidence and decision templates. A new change scaffolded from them passes strict validation without editing structure. | `python3 scripts/check_specs.py --strict <scaffold>` exits 0 after AC references are filled. |
| SDD-03 | `specs/PROCESS.md` gives the agent one ordered procedure — resolve, baseline, read, implement, verify, evidence, handoff — with the exact command for each step and the standing rules (no commits unsolicited, isolated test instance, no private data in evidence). | Read `specs/PROCESS.md`; every referenced command exists. |
| SDD-04 | `scripts/check_specs.py` (standard library only) reports duplicate acceptance IDs and evidence rows citing unknown IDs as errors with path and line, exits 1 on errors and 0 otherwise, and treats missing task coverage as warnings except under `--strict`. | Unit tests on temporary fixtures. |
| SDD-05 | The validator runs inside the standard suite so a broken traceability chain fails `python3 -m unittest discover -s tests`. | `python3 -m unittest discover -s tests` passes. |
| SDD-06 | This change is itself traceable: every criterion appears in `tasks.md` and in evidence under `evidence/` with working directories, commands, results and source revisions. | `python3 scripts/check_specs.py --strict specs/027-agent-sdd` exits 0. |
| SDD-07 | The agent runtime is told these documents exist: the global OpenCode configuration lists the root and checkout agent guides as instructions, paths only, no secrets. | `opencode models` still loads the configuration. |
