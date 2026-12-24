# Project and artifact versioning

## Outcome

Creator records which exact component releases belong to a project and which releases it consumes. A project Git checkpoint captures that combination and the project spec. A catalog artifact publishes, deploys, or runs on its own version.

## Requirements

- Keep one Git checkout for each Creator project. A project's primary service may share the checkout. Give newly published tools an independent canonical checkout. Preserve an existing artifact checkout and its history. A shared service checkout uses a distinct record for each service release.
- A project checkpoint commits its spec and a version manifest that distinguishes project components from reused dependencies. Every entry records kind, ID, exact catalog version, and a release fingerprint. Include the source commit when the catalog-to-source link can be verified. A checkpoint records the selected combination. Existing QA evidence and integration outcomes stay reviewable separately.
- Write published tool source and its public contract to immutable per-version paths in the tool checkout. Keep fixture payloads, private inputs, and runtime data out of automatically generated release records. Updating a tool does not advance other projects' pins.
- Use Creator’s **Versions** page to inspect components and the latest Git checkpoint. Existing project links and dependency pins remain valid. A new checkpoint explicitly records current releases and does not activate a service.
- Adopt existing Storylight and Creator as projects with independent project checkouts. Link their built-in service entries and existing published tools. Keep Storylight’s service source in its established repository and Creator’s service source in the KI checkout while Creator shares the runtime. Retain the Wishlist project and service source in its existing checkout. Scope later supervisor migration to the independent service architecture.

## Acceptance

| ID | Check |
| --- | --- |
| PV-01 | Record two project checkpoints against different component pins and retrieve both exact manifests from Git. The previous checkpoint stays available. |
| PV-02 | A newly published tool has an independent checkout with reviewable release source. Publishing another release preserves prior source and external project pins. |
| PV-03 | Existing Storylight and Creator projects show exact published component links. Existing product sources, releases, and runtime data survive adoption. Repeating the adoption leaves the same projects and checkpoints. |
| PV-04 | Wishlist's verified v1 service source and version manifest are separate commits in the same checkout. A catalog baseline with unverified source has no claimed Git commit. |

## Verification

- The regression suite covers immutable project checkpoints, independent tool release history, and repeatable adoption. All 77 tests passed.
- Creator’s live Versions pages showed nine components for Storylight, three for Creator, and one for Wishlist. Recording the same version selection returned the existing Git checkpoint. The existing Calendar project retains its bridge and tool as two components.
- Adoption kept catalog release counts and Storylight’s working tree intact. The KI reload preserved the Storylight and llama.cpp listener processes. The Storylight and embedded Creator v1 baselines carry catalog versions without a verified source commit.

## Browse recorded versions

Creator’s **Project versions** page lists checkpoints from newest to oldest. Each recorded version opens the project Markdown from that commit and its original component and dependency pins. Current project and component specs open independently of those historical pins. See [Creator spec library](../025-creator-spec-library/spec.md).
