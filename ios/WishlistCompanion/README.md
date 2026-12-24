# Wishlist Companion

Wishlist is a native SwiftUI app for iOS 17 or later and macOS 14 or later. Create several wishlists and use the **Person** field to group them. Existing links from the first build appear in **My Wishlist**. Use a link’s menu to move it to another list, and use **Wishlist Options** to rename, archive, or restore a list.

On iPhone, open Safari or an Amazon product, tap Share → Wishlist, choose a list, then tap Save. If Wishlist is missing from the app row, open More and add it. Inside a list, the share button offers **Export Wishlist** and **Copy Wishlist** for that list. Choose Notes for a note or Messages or Mail for a contact. The list organization follows KI Wishlist, with an added person label. The companion syncs its own lists through private iCloud when both devices use the same Apple Account. If you save offline or close the share sheet before sync finishes, open Wishlist on your iPhone when you are connected to send the pending changes.

- [Spec and acceptance checks](../../specs/018-wishlist-companion/spec.md)
- [Implementation plan](../../specs/018-wishlist-companion/plan.md)
- [Verification evidence](../../specs/018-wishlist-companion/evidence/local-qa.md)

## Xcode setup

Open [WishlistCompanion.xcodeproj](WishlistCompanion.xcodeproj) and use the shared **Wishlist iOS** and **Wishlist macOS** schemes. Choose the same Apple Developer Program team for **Wishlist iOS**, **Wishlist Share**, and **Wishlist macOS**. The iOS app and share extension share the App Group `group.ki.wishlist.companion`. All three targets use CloudKit container `iCloud.ki.wishlist.companion` and the app and extension bundle IDs are `ki.wishlist.companion` and `ki.wishlist.companion.share`. Configure those identifiers in the team's account and associate them with the corresponding App IDs. Creating a CloudKit container permanently reserves the identifier on the team. [Apple’s CloudKit setup](https://developer.apple.com/documentation/cloudkit/enabling-cloudkit-in-your-app) · [Apple’s App ID capabilities setup](https://developer.apple.com/help/account/identifiers/enable-app-capabilities/)

With development profiles installed, run **Wishlist iOS** on the physical iPhone and **Wishlist macOS** on the Mac. Sign into the same iCloud account on both. Save a synthetic link to create the CloudKit development record type `WishlistChange` with Binary field `payload` in a custom private zone named `Wishlist-v1`. If distributing later, deploy that schema to the production environment and verify with distribution-signed builds.

## Build and check

From the KI root, use the appropriate scheme and destination. This example compiles the iPhone app and its embedded extension without signing.

```sh
xcodebuild -project ios/WishlistCompanion/WishlistCompanion.xcodeproj \
  -scheme 'Wishlist iOS' -destination 'generic/platform=iOS' \
  -derivedDataPath "$(mktemp -d)" CODE_SIGNING_ALLOWED=NO build
```

For the simulator, use `generic/platform=iOS Simulator`. For Mac, use **Wishlist macOS** and `platform=macOS`. The fixture checks run independently of signing.

```sh
wishlist_qa_dir="$(mktemp -d)"
xcrun swiftc -module-cache-path "$wishlist_qa_dir/ModuleCache" \
  ios/WishlistCompanion/Sources/Wishlist.swift \
  ios/WishlistCompanion/QA/WishlistChecks.swift -o "$wishlist_qa_dir/wishlist-checks"
"$wishlist_qa_dir/wishlist-checks"
```
