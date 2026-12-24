# Storylight Companion local QA

**Candidate** — Storylight Companion 0.1.0 build 1. Tested from the KI working tree with Xcode 27.2 (27B52). The minimum iOS version is 17.0.

| Area | Result |
| --- | --- |
| Mac export | The authenticated snapshot endpoint returned a bounded ZIP. Fixture checks covered cutoff, collection order, digest metadata, recap provenance, no book-file changes, and no processing jobs. |
| Swift snapshot and storage | The Mac-exported fixture round-tripped into the Swift reader model. Checks passed for chapter-scoped names and equipment, a corrupted payload, duplicate and older imports, refresh, interrupted staging, and local reading state. |
| iOS compilation | Xcode built the iPhone and simulator app bundles. Development signing was disabled for the build checks. |
| Simulator smoke | The app launched on a disposable iPhone 17 Pro simulator. Opening a Mac-generated fixture through the simulator's document URL showed the import confirmation with the correct book, chapter count and world coverage. |
| Physical iPhone | Signing, install, launch, upgrade, AirDrop and VoiceOver checks pending. The paired phone was disconnected and the Mac reported zero valid signing identities. |
| Release | Candidate only. The export-capable Storylight service needs a published commit and exact dependency pin. The iOS candidate also needs a source commit and complete device evidence before promotion. |

From the KI checkout, run the Storylight Python tests using the Mac studio's installed runtime dependencies. To repeat the cross-language check, generate files with `python3 storylight/audiobook-studio/test_companion.py --fixtures /tmp/ki-storylight-fixtures`, compile `Snapshot.swift`, `Library.swift`, and `QA/SnapshotChecks.swift` with macOS `swiftc`, and give the resulting test executable the fixture directory.

The [Xcode project](../../../ios/StorylightCompanion/StorylightCompanion.xcodeproj/project.pbxproj) has the shared `StorylightCompanion` scheme. Build with `xcodebuild` using the project, that scheme, and the generic iOS and iOS Simulator destinations. In the managed shell, the nested Swift macro sandbox required `OTHER_SWIFT_FLAGS='$(inherited) -Xfrontend -disable-sandbox'` for these local build checks. The checked-in project uses normal Xcode defaults for local signing.

The candidate's [build receipt](build-receipt.json) uses the catalogue format. Simulator interaction beyond document-open confirmation remains pending.

Final run: 75 Storylight Python tests and five world visibility JavaScript tests passed. The Swift fixture check passed with the final candidate sources.

## Reader and feedback update

Version 0.2.0 build 2 built with the existing Xcode development team and installed over the previous app on the wired iPhone 15 Pro. The Mac service was restarted when idle and recognized both updated routes. The revised Storylight suite passed 76 tests. The Swift fixture check covered full chapter text, scene descriptions, and feedback surviving removal of a downloaded book. Interactive chapter gestures and user feedback handoff on the physical phone remain to be checked.
