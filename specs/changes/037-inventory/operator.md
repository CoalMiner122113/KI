# Inventory on the Mac

Inventory runs inside KI. After the updated hub is installed, open **Services → Inventory** in an unlocked KI session. It starts with empty, private **Pantry** and **Wardrobe** inventories. Use **New inventory** for furniture, electronics or other groups. Keep a separate inventory for anything that needs its own sharing permissions.

## Before a shopping trip

1. **Add item** records a name and quantity. For example, set rice to 0.5 kg, enter a minimum of 1 and put “Top shelf” in Location. For clothes, a location and notes about size or color may be more useful than a minimum.
2. Use **Restock** to find items at zero or below their minimum. **Expiry alerts** includes past dates and the next seven days. **Check count** shows anything never confirmed or last checked at least 30 days ago.
3. Select an item name to change the count. Use **Confirm** after verifying it in person. An edit clears the previous check. An empty item can stay on the list at zero so it appears in Restock. **Remove** deletes the selected item after confirmation.
4. Refresh to see the latest phone updates. If someone has changed the same item, review the new count before editing again. The Mac must be awake and reachable for a fresh copy or a save.

## Use the local KI model

Select an inventory and open **Ask KI**. Try “Which staples should I buy to reach my minimums?” or “I used half a kilogram of rice. Update the count.” The local model receives the question, the Mac date and the selected inventory's item data, including notes. It can suggest new counts and minimums for existing items. Review the proposed values and choose **Apply change** or **Dismiss** for each one. No suggestion runs automatically. Start a local model from **Inference** to use this feature. The other controls and filters work with the model stopped.

## Share only the pantry

Configure KI's optional private device listener and the path in the [iPhone guide](../../../ios/InventoryCompanion/README.md). Open **Sharing & iPhone**. Enroll your phone and your partner's separately. Give the partner only the partner token and check **Pantry**. The owner can read and update all inventories. The partner starts with none and can read, add, edit and confirm items in shared inventories. The Mac controls deletion and sharing.

There is one active token per role for up to 90 days. Anyone with a token and network access can use it. Keep each token on its intended phone. Revoke a copied or lost token, then enroll again. Replacing a partner clears their previous shares. A phone outside the network can read its last copy with the original refresh time. A successful refresh replaces it with the currently authorized inventories. The app clears its local connection and copy when the server rejects a revoked token.

For others, select one inventory and use **Export to Excel**. The workbook includes all its items, notes, locations, dates and confirmation details, even when the view is filtered. Review it before distributing. An exported copy has no live access and cannot be recalled.

## Storage and delivery

The authoritative SQLite database is `inventory.sqlite3` under the KI home, normally `~/Library/Application Support/KI`. Use the SQLite backup API or stop the hub before copying the database. Protect the backup as personal data. Keep it outside Git.

See the [device contract](contract.md), [source checks](evidence/2027-01-02-mac.md) and [first Mac and iPhone delivery](evidence/2027-01-02-delivery.md). The [Inventory signing job](../035-ios-renewal/evidence/2027-01-02-inventory.md) uses the same six-day policy as Storylight. Check it with `python3 ki_ctl.py ios status` and follow the [renewal guide](../035-ios-renewal/operator.md) for private delivery or Xcode fallback. Signing leaves the separate 90-day Inventory connection deadline unchanged.
