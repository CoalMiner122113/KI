# Storylight Companion development

This SwiftUI iPhone project lives in the KI repository. It uses the shared `StorylightCompanion` scheme and targets iOS 17 or later. The Mac exporter and feedback inbox live in the separately versioned `~/Developer/KI/services/storylight/` checkout.

- [Product spec and acceptance](../../specs/016-storylight-companion/spec.md)
- [Reference images and chapter reading follow-up](../../specs/021-storylight-companion-reading/spec.md)
- [Snapshot and feedback contract](../../specs/016-storylight-companion/contract.md)
- [Mac source revision](../../specs/015-ios-app-catalogue/source-baseline.md)
- [Physical device signing and installation](../../specs/015-ios-app-catalogue/device-delivery.md)

In the Mac studio, open a character or equipment article in **My world → World building** and choose **Manage reference image**. Pick a book image, upload one, or select an approved collection version. Set the reveal chapter and export a new snapshot for iPhone from the project menu. Use **Generate / resume summaries only** in the Mac summary tools to prepare any missing chapter summaries before export.

## Source map

- `StorylightApp.swift` owns Library, World, chapter navigation, and the feedback screens.
- `ChapterScreen.swift` owns the two-pane reader and scene details.
- `Snapshot.swift` decodes and verifies the exchange format and computes spoiler-scoped wiki views.
- `Library.swift` owns atomic snapshot activation, local reading state, and the feedback outbox.
- `QA/SnapshotChecks.swift` exercises the reader and storage against the Mac exporter.

## Build and check

From the KI root, open `ios/StorylightCompanion/StorylightCompanion.xcodeproj` in Xcode. Run the shared scheme on an iPhone simulator. For a physical device, select your development team and an unlocked, registered iPhone. Keep the bundle ID consistent for in-place updates.

From the KI root, these commands build without signing and run the synthetic exporter-to-reader check. Install the Mac studio's Python requirements first.

```sh
xcodebuild -project ios/StorylightCompanion/StorylightCompanion.xcodeproj \
  -scheme StorylightCompanion -destination 'generic/platform=iOS' \
  -derivedDataPath "$(mktemp -d)" CODE_SIGNING_ALLOWED=NO build

fixture_dir="$(mktemp -d)"
python3 "$HOME/Developer/KI/services/storylight/audiobook-studio/test_companion.py" --fixtures "$fixture_dir"
xcrun swiftc ios/StorylightCompanion/Sources/Snapshot.swift \
  ios/StorylightCompanion/Sources/Library.swift \
  ios/StorylightCompanion/QA/SnapshotChecks.swift -o "$fixture_dir/snapshot-checks"
"$fixture_dir/snapshot-checks" "$fixture_dir"
```

On device, import a fresh snapshot, confirm the chapter text and scene details, then save and export a suggestion and import it on the Mac. Record compiled, installed, launched, and interactive acceptance results separately in the [companion evidence](../../specs/016-storylight-companion/evidence/local-qa.md).

## Local code signing

For a device build, create an untracked `Signing.local.xcconfig` beside `Signing.xcconfig` and set `DEVELOPMENT_TEAM = YOUR_TEAM_ID`. The shared configuration includes it when present. Keep personal signing settings out of the project file.
