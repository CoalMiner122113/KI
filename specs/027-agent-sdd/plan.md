# Plan

The SDD process exists in prose (spec 026, AGENTS.md files) but is not enforced for filesystem agents: the canonical `specs/changes/` home is unimplemented, entry documents sit below the workspace root, and nothing checks the criterion-to-evidence chain. This change builds the agent-facing surface only; Creator UI, approvals and remote editing stay in spec 026's scope.

Decisions:

- Entry points are plain files (root `AGENTS.md`, opencode `instructions`) rather than new KI code — zero runtime risk, immediate effect.
- The validator is a standalone standard-library script, wired in as a unit test, so it runs in the existing suite without new dependencies.
- Legacy specs are validated warning-only; `--strict` applies to new or scaffolded specs. This keeps the suite green while history is migrated.
- Evidence tables keep their existing columns and gain a required source-revision line.
