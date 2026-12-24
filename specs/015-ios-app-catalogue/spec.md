# KI iOS App Catalogue

**Status** — Draft 0.1 for review

## Outcome

From **Creator → KI Catalog → iOS Apps**, find iPhone apps that work with KI, see their owning projects and dependencies, and use the existing spec, plan, QA and refinement workflow to evolve them.

## Requirements

- Give an iOS app a stable ID, display name, purpose, owning Creator project, canonical source checkout when provisioned, and a stable project-spec link. Extend the [KI taxonomy](../004-hub/taxonomy.md) with a client artifact kind, `ios-app`. The Mac services it uses retain their own lifecycle controls.
- Show draft entries and their review stage. For each released version show the app version and build, source commit, approved spec revision, exact KI dependency pins, supported interchange contract versions, and acceptance evidence. Pending dependency versions remain visibly unresolved until a build resolves them.
- Use Creator's project spec review and approval, implementation plan, ordered tasks, QA, and project checkpoint conventions. A refinement starts from a selected released version and preserves the app ID. Saving a spec or checking a build leaves its released record intact. Publishing a checked release creates an immutable record. Installation and distribution require their own explicit action.
- Each app entry records the Xcode project or workspace and shared scheme, bundle ID, minimum supported iOS version and its [device installation procedure](device-delivery.md). Track simulator QA, device build, and verified physical install and launch as distinct evidence. KI records the results. Xcode handles development signing and installation for the first delivery path.
- The first entry is **Storylight Companion**, owned by the existing Storylight project. It starts at draft spec with no companion build or release pins. Its initial Mac dependency is the Storylight service with snapshot export support. Record the exact export-capable release when it exists. The client has no inference or rendering dependency of its own.
- Catalogue metadata describes development and releases. Keep live library contents, reader snapshots and device credentials in their respective runtime stores.

## Acceptance

| ID | Check |
| --- | --- |
| IOS-CAT-01 | Open iOS Apps in Creator and find exactly one Storylight Companion seed entry with working links to the owning project and first spec. Reload and rerun the seed with the same result. |
| IOS-CAT-02 | Walk a fixture app from an approved spec through a checked iOS build. The app remains a draft until explicit publication. A retained release records its source, build, dependency pins and evidence. |
| IOS-CAT-03 | Refine a released app and publish a subsequent version under the same app ID. Both release records and a checkpoint pinned to the earlier version still resolve after reload. Existing tool and service catalogue views still operate. |
| IOS-CAT-04 | Inspect a failed build or an unresolved Mac dependency. Creator shows the blocker and retains the draft. Publication rejects the candidate until its evidence and dependency pins are complete. |
| IOS-CAT-05 | On the KI Mac, use Xcode to sign, install and launch a small fixture app on a physical iPhone. Record the tested build and device result. Install a second build with the same bundle ID and signing identity and verify that a saved fixture value survives the update. A simulator pass or unsigned device build leaves physical-device QA pending. |
