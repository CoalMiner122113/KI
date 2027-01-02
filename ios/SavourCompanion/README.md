# Savour Companion

Savour is a read-only recipe book for iPhone. Make changes in **KI → Services → Savour** on the Mac. The [change spec](../../specs/changes/036-savour/spec.md) describes how the app and MCP clients share the Mac library.

## Connect an iPhone

1. Arrange private Tailscale HTTPS access to the Mac. Forward only `/savour-device/v1/` to Savour at `127.0.0.1:18770`, preserving the original request host and path. Keep the browser, KI controls and MCP endpoint local.
2. In Savour on the Mac, open **iPhone & MCP → iPhone**. Save the Mac hostname, for example `mac.example.ts.net`. Enter a name for this phone and select **Create token**. The token appears once and expires after 90 days.
3. In the iPhone app, enter the **iPhone address** such as `https://mac.example.ts.net` and the **Access token**, then tap **Connect**. Use a separate token for each phone. The app stores the token in the device Keychain and refuses redirects.
4. Search by dish, ingredient, tag or cookbook. Combine a cookbook with **Favorites**. Open a recipe to adjust servings, check off ingredients and follow numbered steps. These changes last for the current view. The original quantities, instructions and timing remain on the Mac.

Savour refreshes on foreground entry and when you pull down or tap **Refresh**. The last valid recipe library stays available offline. Photos download separately and may be missing until the next successful refresh. The phone keeps a protected local copy excluded from backups.

Use the gear to replace an expired token. To retire a connection, revoke its token on the Mac and choose **Forget this library** on the phone. Revocation alone leaves the offline copy readable. Forget the current library before switching to a different one.

## Build and verify

Open `SavourCompanion.xcodeproj` in Xcode and use scheme `SavourCompanion`. The bundle ID is `local.ki.savour-companion`. The app targets iOS 17 and reads snapshot format 1. The Debug simulator also accepts a disposable HTTP fixture at `127.0.0.1`. Physical devices require the private HTTPS address. Development signing, device installation and catalogue publication are separate steps under the [delivery guide](../../specs/015-ios-app-catalogue/device-delivery.md).

Run the following in this directory. The first check exercises offline restoration, validation, search, serving calculations, failed replacement and connection parsing. The build commands leave signing disabled.

```sh
./QA/check.sh
work=$(mktemp -d)
xcodebuild -quiet -project SavourCompanion.xcodeproj -scheme SavourCompanion -configuration Debug -destination 'generic/platform=iOS Simulator' -derivedDataPath "$work" CODE_SIGNING_ALLOWED=NO build
xcodebuild -quiet -project SavourCompanion.xcodeproj -scheme SavourCompanion -configuration Release -destination 'generic/platform=iOS' -derivedDataPath "$work" CODE_SIGNING_ALLOWED=NO build
```

For integration checks, pipe a synthetic library response into `./QA/check.sh -`. With an isolated service running, pass its URL to `./QA/check.sh --service http://127.0.0.1:PORT` and supply a disposable phone token on standard input. This checks the snapshot, reopens the cache offline and reads the first available photo with the expected `X-Savour-Photo` reference. Keep credentials out of command arguments and logs.
