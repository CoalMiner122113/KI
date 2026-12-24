# Wishlist Companion

Save a product or web link from the iPhone share sheet, organize multiple lists by person, open them on a MacBook, and export a copy to Apple Notes or send it to a contact.

## First release

- Open a page in Safari or a product in Amazon, tap Share, and choose **Wishlist**. Choose an active list, review the link and its suggested name, change the name if desired, and tap **Save**. The share extension accepts a web URL or the first web URL in shared text. It confirms the local write before attempting iCloud sync. The app also accepts a link pasted into **Add Item**.
- Create, rename, reassign, archive, and restore multiple lists on iPhone (iOS 17+) or Mac (macOS 14+). Each list has a stable ID, title, optional description, timestamps, and optional archive time, following KI Wishlist. An optional person label groups related lists. Browse active and archived lists separately. The initial **My Wishlist** contains any links from the single-list build.
- Search within a list, open its links, move or remove items, and share one item. Saving a URL twice in the same list shows one row. The same URL can appear on different people’s lists. Duplicate checking folds host case, ignores fragments and default ports, and preserves query strings and short URLs.
- Use **Export Wishlist** to send the selected list as titled text with full links. Choose Notes to create or append to a note, or choose Messages or Mail and select a contact. **Copy Wishlist** provides the same text for pasting into Notes or another app. An exported copy reflects the list at the time it was shared.
- Devices signed into the same Apple Account use a private CloudKit database. Both devices can manage lists and move, add, and remove items. The lists are usable offline. The app syncs on foreground entry, after edits, on request, and periodically while open. The share extension attempts sync after saving and leaves offline items queued for the next foreground sync. The app indicates when it last synced or why sync is paused. The local list is paired to the first iCloud account it syncs with to prevent accidental upload to a different account.

## Item names and descriptions

Both the companion and KI Wishlist support an item name, optional description, and optional web link. The companion calls the detail **Description**. The KI owner view and API use the existing **Notes** field and `notes` property. Existing item notes serve as descriptions.

In the companion, open a list and choose **Add Item**. Save an item by name, with or without a link. When a valid link is supplied without a name, derive a name from the URL. Save validates the form and displays errors for an empty entry, invalid URL, or duplicate link. Edit an item from its row menu. The share extension can save a description with its incoming link. Search and exports include descriptions, and moving an item retains them.

The KI service stores the name and notes with the item and shows both in its list and recipient views according to existing sharing permissions. Its owner form supports adding and editing items by name with the URL left blank.

## Acceptance

| ID | Check |
| --- | --- |
| WL-01 | Share a Safari page, an Amazon product, and a text payload containing a product link. Save each and check the correct destination, readable name, and local persistence after relaunch. Cancel and verify no entry is created. |
| WL-02 | Save in airplane mode, relaunch and open the local list. Verify invalid links are rejected, exact duplicates appear once, and simultaneous writes preserve both items. |
| WL-03 | Export multiple items to Notes and verify the titles and full product URLs appear. Send a copy via Messages or Mail using a test contact. Verify single-item share and the copy fallback. |
| WL-04 | On the same Apple Account, add on iPhone and view on Mac, then add on Mac and view on iPhone. Remove a synced item, reconnect an offline device and verify it stays removed. Confirm offline changes sync on foreground entry and a different account pauses sync. |
| WL-05 | Build the embedded extension and both apps. On physical iPhone and Mac, exercise search, opening links, save errors, and the layout at accessible text sizes. |
| WL-06 | Create two lists for one person and another list for a second person. Check grouping, rename and reassign a list, archive and restore it, and confirm stable identity and retained items. |
| WL-07 | Open an existing single-list store and verify its saved links still appear in My Wishlist. Save the same URL to different lists, move an item between lists, and export only the selected list. Use the iOS share extension to save to a named list. |
| WL-08 | Sync two synthetic stores with different lists and items. Verify deterministic reconciliation of concurrent list updates and atomic item moves through replay and retries. |
| WL-09 | In the iPhone app and KI owner view, add a named item with a description and no URL, reopen the list, and edit its name and description. Verify errors leave the form open and prior saved data intact. In the companion, check that moving and exporting retain the description. |
