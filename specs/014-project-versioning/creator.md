# Creator project

## Outcome

Take an operator's requirements through spec review, tasking, QA and delivery of versioned KI services and tools.

## Scope

- Creator is the service that owns the project workspace and creation workflow. The current release is served by the KI runtime from the existing KI checkout.
- Tool Builder and Service Builder are published tools with separate Git release histories. Creator uses their contracts to build and check candidates.
- OpenCode and llama.cpp are shared KI services that Creator can use for coding and inference. Their selected catalog versions are explicit project dependencies.

## Acceptance

- An operator can find the Creator service and both builder tools in this project's component list and open the exact published spec for each.
- A tool or service refinement preserves the existing artifact ID, checks the candidate and records the release independently from the project checkpoint.
- A project checkpoint records the released components and reused versions. Checking out an earlier project commit recovers its spec and version manifest.
- Creator’s eventual move to an independently supervised service follows the KI architecture and uses isolated restart and rollback tests.

## Existing releases

The initial project checkpoint records the current catalog combination. Source provenance for the embedded Creator runtime requires a separately verified link from the running release to a Git commit.
