# Wishlist Companion local QA

**Candidate** — Wishlist 0.1.0 build 1, checked from the KI working tree using Xcode 27.2 (27B52).

| Check | Result |
| --- | --- |
| WL-01 | Synthetic URL and product-message parsing passed, including full query strings and an Amazon short link. On the simulator, Wishlist accepted a text share, prefilled its URL, saved a revised link through the extension, and displayed it when the app reopened. A separate simulator UI check opened a loopback fixture in Safari, shared it through the Page Menu, saved it in Wishlist and verified the new item in the app. Physical Safari and Amazon app shares and cancellation remain pending. |
| WL-02 | Swift checks passed for loading after reopening storage, invalid URL rejection, duplicate suppression and concurrent writes from two instances using the same directory. Airplane mode on a physical iPhone remains pending. |
| WL-03 | Swift checks verified the exact export text for the full list and a single item. On the simulator, Export Wishlist opened the system share sheet with the item title and full URL. This simulator runtime had no Notes app. Saving to Notes and delivering a copy to a test contact remain pending. |
| WL-04 | Two local stores and an in-memory remote converged after an interrupted upload, preserved changes from both sides, suppressed duplicates, kept removals through out-of-order replay, synchronized a deliberate re-add, and refused a different account. Live CloudKit sync remains pending. |
| WL-05 | Unsigned iPhone, iPhone simulator and native macOS builds passed. The Mac app contained both arm64 and x86_64 slices. The built iPhone app embedded `WishlistShare.appex` with the Share extension identifier. An ad hoc local build launched on an isolated iPhone 17 Pro simulator and displayed the empty list, Add Link, search and the local build’s sync status. The simulator UI check added a link and verified it persisted after relaunch. Signed device installation and physical accessibility checks remain pending. |

Run the Swift fixture checks and Xcode builds from the [development guide](../../../ios/WishlistCompanion/README.md). The build destinations were `generic/platform=iOS`, `generic/platform=iOS Simulator`, and `platform=macOS`. Inside the managed shell, SwiftUI macros required the command-line override `OTHER_SWIFT_FLAGS='$(inherited) -Xfrontend -disable-sandbox'`. CoreSimulator interaction ran outside that shell sandbox. Plist validation and `git diff --check` passed.

The available development profile did not include the Wishlist App Group or CloudKit container. Signed device acceptance requires an authorized Apple Developer team to provision the identifiers in the development guide.

## Personal Team installation

On November 24, 2026, an iPhone-only preview built and signed with the available Personal Team, then installed and launched on an iPhone 15 Pro using Xcode's `devicectl`. The temporary preview source used the same app and share extension bundle IDs, with a team-scoped Keychain access group for local link storage. Deep signature verification passed and both signed bundles declared the same Keychain access group. The app and extension development profiles expire December 1, 2026.

The preview runs with iCloud disabled. The App Group and CloudKit signing setup in the main project still applies to the sync-enabled build. On-device capture and Notes export were outside the installation check.

## Multiple wishlists and people

Version 0.2.0 build 2 uses the KI Wishlist list and item relationship documented at service source revision `057d598fd8313669f2b6b5a0518c78b1e4b359f7` and project checkpoint `574e22160c63dccd724b4c9a65bada03a5365025`. Companion changes were checked from the KI working tree at base `275ec691bbe35b45346f0e8e2322747c4e8ad977`.

The Swift fixture checks passed for decoding single-list records into My Wishlist, keeping the same URL in separate lists, moving links and collapsing destination duplicates, renaming and reassigning a list, retaining archived items, rejecting an archived save destination, restoring a list, scoping export, and reconciling concurrent list revisions and moves over a replayed change feed.

The iPhone, iPhone simulator, and native macOS builds passed. The simulator UI test created two lists for the same person, checked the shared section, exported a list by name, selected the other list in the share extension, and verified the saved link on reopening its destination. The signed Personal Team build installed over the existing iPhone 15 Pro preview with the same bundle IDs and Keychain group. That preview still runs with iCloud disabled.
The iPhone was locked during the installation check, so Xcode could not verify a physical launch of 0.2.0.

## Item names, descriptions, and manual entry

Version 0.3.0 build 3 documents the shared item-details contract with KI Wishlist. The owning KI spec uses the existing `notes` property for the description. All four KI service HTTP tests passed. A separate temporary-database check created a named item with Notes and no URL, reopened it, and edited both fields.

The companion’s iPhone and native Mac Xcode builds passed. Swift fixtures passed validation, legacy record reads, name-only creation, stable identity through an edit, description preservation through a move and simulated sync, and export. On an iPhone simulator, tapping Save with an empty form displayed an error. Entering a name and description with an empty link saved the item and showed both fields after relaunch.

The Personal Team preview installed over the existing iPhone 15 Pro app and launched successfully. The physical installation check did not create any items.
