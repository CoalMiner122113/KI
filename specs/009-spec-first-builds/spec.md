# Spec first builds

Tool Builder and Create Service share the structured spec and Markdown representation. Service requirements include a loopback port and operator workflow. Tool requirements include an input fixture and its expected output under the declared contracts.

1. Save an immutable revision before generation. Reopening a revision displays its saved requirements and build destination. Building uses the saved server-side revision even if a newer one exists.
2. Tool Builder uses KI’s existing generation queue. The resulting draft carries the originating revision and uses its declared contracts. A successful example check is bound to the exact draft, including its code, workflow, and runtime settings.
3. Create Service can send the saved spec and workflow to a dedicated OpenCode session or submit the requirements to the bundled Service Builder. OpenCode drafts the candidate in its reply. KI assigns the loopback manifest and uses the same static validation, candidate catalog, isolated lifecycle checks, and promotion path as Service Builder.
4. Candidate review shows the spec first. Workflow and implementation details are available on demand. Service checks report runtime evidence separately from acceptance criteria that need operator review. Editing a service candidate clears its lifecycle evidence.
5. Promoted versions remain addressable and retain the build revision as provenance. The spec revision identifies the original generation requirements. Edits in the candidate workspace are separate from the immutable requirements snapshot.

Service generation supports the current standard library Python loopback service contract. Workflows can compose existing KI tools by published version. OpenCode builds do not add missing tools automatically.
