# Inventory Companion

Use **KI → Services → Inventory** on the Mac to manage your inventories. On iPhone, see what’s on hand, check quantities and update the same records before a shopping trip. The [device contract](../../specs/changes/037-inventory/contract.md) describes the shared format.

## Connect privately

1. Use a Mac running KI with its private device listener enabled. In **Creator → iPhone setup**, save the Mac’s Tailscale hostname. The listener normally runs at `127.0.0.1:18769`. The private HTTPS proxy needs to forward `/inventory-device/v1/` to that listener, preserving the hostname and full path. Keep the operator interface local. Add this path alongside existing companion routes.
2. In **Inventory → Sharing & iPhone**, enroll **Your iPhone**. Copy the token when it appears. An owner token grants access to every inventory. Tokens expire after 90 days.
3. Connect the phone to the private network, open **Inventory**, and enter the Mac’s HTTPS address such as `https://mac.example.ts.net` and the token. Tap **Connect**. The phone keeps the token in its device-only Keychain.
4. To share a pantry, enroll **Partner’s iPhone** separately and check **Pantry** under **Share with partner**. The partner needs private network access and their own token. Leave other inventories unchecked to keep them private. Only one phone per role can be enrolled at a time.

Revoke a lost token on the Mac. Removing a share or revoking a token blocks future access immediately. A disconnected phone can still read its last copy until it reconnects. Use the person menu on the phone and choose **Disconnect** to erase its copy and stored connection before switching users.

## Check and update

Tap the title to switch inventories. Search names, units, locations or notes. **Restock** shows empty items and those below the target. **Dates** shows past dates and the next seven days. **To check** shows items never checked or last confirmed at least 30 days ago. These checks reflect the time shown under the title. Pull down or tap **Refresh** for current counts and dates.

Tap **+** to add an item, tap a row to edit, or tap the circle to confirm the displayed count. Editing clears an earlier confirmation. The Mac handles removal, sharing, KI suggestions and Excel exports.

The phone reads the last successful copy offline. A connection is required to save on the Mac. If the reply is interrupted, refresh to check the item or use **Retry change**. Retry keeps the original request ID across relaunches. The phone never resends a change automatically. After a conflict, review the latest item before editing again.

## Build and verify

Open `InventoryCompanion.xcodeproj` with the shared **InventoryCompanion** scheme. The app targets iPhone on iOS 17 or newer, bundle `local.ki.inventory-companion`, format 1. See [KI device delivery](../../specs/015-ios-app-catalogue/device-delivery.md) for the separate signing and installation procedure.

Run these checks from the KI checkout. Use the local ad hoc simulator signature so the app can access its simulator Keychain.

```sh
sh ios/InventoryCompanion/QA/check.sh
cd ios/InventoryCompanion
xcodebuild -project InventoryCompanion.xcodeproj -scheme InventoryCompanion \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath "$(mktemp -d)" \
  CODE_SIGN_IDENTITY=- build -quiet
```

The Swift harness uses a temporary cache and simulated Keychain. To exercise the HTTP client as well, pass `INVENTORY_QA_ORIGIN` and `INVENTORY_QA_TOKEN` in its subprocess environment. Use an isolated listener on `http://127.0.0.1:<port>` and a synthetic partner token with at least one shared inventory. The test adds, edits and confirms a disposable item. Loopback HTTP is available only in the harness and debug simulator builds.
