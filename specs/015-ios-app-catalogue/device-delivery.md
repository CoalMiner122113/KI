# Build and install a KI app on iPhone

**Status** — Proposed local delivery procedure. Physical-device acceptance is pending.

## First delivery path

1. Open the candidate's Xcode project or workspace on the KI Mac. Select its shared scheme. Record the source commit, app version and build, minimum iOS version, and Xcode version. Run the app's simulator checks.
2. In Xcode, sign in with the operator's Apple Account. In **Signing & Capabilities**, select the team, enable automatic signing, and use the app's stable, unique bundle ID. Pair an unlocked iPhone in Device Hub, initially by cable, and enable Developer Mode on the phone when prompted. Select the iPhone as the destination and choose **Run**. Xcode provisions the development build and installs it directly. [Run on a physical device](https://developer.apple.com/documentation/Xcode/running-your-app-on-simulated-or-physical-devices) · [Enable Developer Mode](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device)
3. Launch the installed app from the Home Screen after ending the Xcode session. For the first dry run, use a small fixture that saves a local value. Install a second build with the same bundle ID and signing identity, then verify the value survives. For Storylight, also import a synthetic reading snapshot via AirDrop and reopen it offline after disconnecting the Mac. [Storylight acceptance](../016-storylight-companion/spec.md#acceptance)
4. Record separate outcomes for simulator tests, device compilation, signing, install, launch and upgrade. Include the project revision, app version and build, bundle ID, Xcode version, iPhone model and iOS version, and any error diagnostics. Keep signing keys, accounts, provisioning profiles and device identifiers out of catalogue records.

## Signing and export

A free Apple Account can use Xcode's Personal Team for initial on-device testing. Apple states that these provisioning profiles expire seven days after issuance, at which point the test build may need to be rebuilt and reinstalled. Record the signing route used so a short-lived test install is visible in the receipt. [Apple developer account overview](https://developer.apple.com/help/account/basics/about-your-developer-account)

Use direct Xcode installation for the first milestone. A separately requested installable package would use an Xcode archive, an eligible signing team and the registered-device distribution route. Record that as a distinct procedure if needed. Storylight's AirDrop export carries the reading snapshot. [Apple registered-device distribution](https://developer.apple.com/documentation/xcode/distributing-your-app-to-registered-devices/)
