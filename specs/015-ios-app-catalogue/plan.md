# KI iOS App Catalogue implementation plan

**Status** — Proposed

1. Extend Creator's catalogue and project version records for an iOS client artifact. Review `ki/creator_catalog.py`, `ki/creator.py`, `ki/project_versions.py` and `ki/web/creator/` for the existing release, review and evidence conventions. Make the data change additive and verify that existing project checkpoints resolve.
2. Add the iOS Apps filter, app detail and links into the owning project. Seed Storylight Companion under Storylight's existing project ID using an idempotent adoption. Keep the repository index as the spec intake until the Creator view is implemented.
3. Prove the [local Xcode installation path](device-delivery.md) with a small fixture app as soon as an iPhone is available. Add a native app delivery record that captures the approved revision, checkout commit, Xcode build identity and separate build and device evidence. Keep signing, installation and distribution outside Creator's automatic publish path.
4. Verify with an isolated KI store and a synthetic app release. Exercise the catalogue in Creator, then record the tested tree, commands, exit codes and UI evidence under this feature's `evidence/`.
