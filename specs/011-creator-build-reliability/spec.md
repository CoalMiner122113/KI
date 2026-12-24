# Creator build reliability

For future Creator orchestration, the [automated creation cycle](../010-creator/spec.md#automated-creation-cycle) supersedes the separate task, QA, build, and publication controls shown here. The constraints on provenance, bounded repair, context, and isolated checks remain applicable.

## Outcome

Creator can take an approved spec through generation, isolated checks, and review while preserving the exact approval. A developer can recover a failed first candidate in OpenCode and bring it back through Creator. Calendar is the reference integration case. The automated fixture works without Calendar access.

## Requirements

- **CB-01. Structured generation.** Generate source in a schema-constrained envelope. Creator supplies the approved tool schemas and fixture. Classify invalid JSON, missing source, Python errors, and an invalid entry point before executing a candidate. The Tool Builder's existing standalone interface remains available.
- **CB-02. Bounded repair and provenance.** Allow at most one automatic generation repair. Give it the failed candidate when available and the failed check. Stop when the error repeats. Retain the model, prompt version, token budget, finish reason, and result per attempt without storing raw prompts or rejected source in diagnostic history.
- **CB-03. Recover an implementation through OpenCode.** Provide a revision-scoped staging directory and explicit import for the first candidate. Verify the approval and QA checkpoint before import. Compile and run the same isolated example as the automated builder. Review the resulting diff and preserve publication as an operator action. A spec, contract, dependency, fixture, or task change requires a new approval.
- **CB-04. Model context.** Expose configured, active, and native limits separately. Use the effective window, reserve room for output, and count the rendered prompt before dispatch. Deliver a typed blocker at the limit. Make the same limit visible to the OpenCode provider. Do not alter the running model or its configured window implicitly.
- **CB-05. Stage context.** Give planning and QA the contract, criteria, dependencies, and runtime constraints. Give generation and repair the approved packet and only the failure evidence relevant to that stage. Explain the corresponding Creator action when asked to retry or inspect a failure.
- **CB-06. Integration readiness.** Treat synthetic checks and live integrations as distinct evidence. Identify host Calendar actions during plan preflight and require an explicitly approved integration dependency for that work. A synthetic fixture can use a deterministic test double. A live Calendar check requires a separate operator decision.

```mermaid
flowchart LR
    A[Approved spec and plan] --> B[Capability and context preflight]
    B --> C[Constrained source generation]
    C --> D[Compile and inspect candidate]
    D -->|Repairable| E[One repair with evidence]
    E --> D
    D -->|Source accepted| F[Isolated fixture]
    C -->|Generation stops| G[OpenCode staging checkout]
    G -->|Explicit import| D
    F --> H[Review evidence and diff]
    H --> I[Explicit publication]
```

## Acceptance

Replay malformed JSON, a missing source field, invalid Python, a repeated validation failure, and a prompt that exceeds the output-reserved context. Exercise a first candidate imported from staging, then prove a spec edit invalidates its authorization. Verify a synthetic Calendar fixture cannot write to Calendar. Verify a plan calling AppleScript without a declared host integration is blocked despite criterion coverage.
