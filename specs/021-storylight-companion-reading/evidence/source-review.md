# Storylight Companion source review

Reviewed 2026-11-24. The KI and iPhone working tree was based on `275ec691bbe35b45346f0e8e2322747c4e8ad977`. The Mac Storylight working tree was based on `610c6ada7981a8662f2115a93eea6e5fda395f5f` and included local chapter reflow changes. These revisions identify the reviewed bases. Candidate source and release pins will be recorded after implementation.

| Area | Baseline observation |
| --- | --- |
| Mac reference imagery | The snapshot attaches eligible character portraits. The collection catalogue has approved, versioned equipment assets, with existing equipment pins tied to scenes. World item imagery needs an explicit article assignment. [Exporter](../../../storylight/audiobook-studio/companion.py) · [Collection catalogue](../../../storylight/audiobook-studio/library.py) |
| iPhone World | The visible article already filters images by chapter limit and displays them in article detail. Row indicators and the character image filter can share that result. [Snapshot reader](../../../ios/StorylightCompanion/Sources/Snapshot.swift) · [World UI](../../../ios/StorylightCompanion/Sources/StorylightApp.swift) |
| iPhone Chapters | The upper and lower panes currently take half the reading area each. The reader uses `recap` when full text is missing. Preferences and anchors live in device-local reading state. [Chapter reader](../../../ios/StorylightCompanion/Sources/ChapterScreen.swift) · [Reading state](../../../ios/StorylightCompanion/Sources/Library.swift) |
| KI release | The iOS catalogue requires a Storylight service dependency and verifies supported snapshot formats against the selected service release. [iOS catalogue integration](../../../ki/creator_ios.py) · [Source pairing](../../015-ios-app-catalogue/source-baseline.md) |

## Checks run

- Generated synthetic v1 fixtures with `test_companion.py --fixtures`, compiled `Snapshot.swift`, `Library.swift`, and `QA/SnapshotChecks.swift` with `xcrun swiftc`, and ran the Swift checks on the fixtures. Spoilers, digests, refresh, interruption recovery, and existing reading state passed.
- `node --test storylight/audiobook-studio/test_world_visibility.cjs` passed all five tests.
- The proposed acceptance checks, simulator and physical-device verification, and release pairing are pending implementation.
