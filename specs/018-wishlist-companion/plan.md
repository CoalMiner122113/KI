# Wishlist Companion implementation plan

Build a SwiftUI app with iOS and native macOS targets in this checkout. Embed a UIKit share extension in the iOS build and use an App Group directory for the phone app and extension. The Mac app has its own sandboxed local store. Both use the same Swift model and CloudKit implementation.

Use an atomic file per immutable change. An addition stores a stable ID, name, URL and creation date. A removal records the addition IDs currently observed for that URL, so replay cannot restore deleted entries and a deliberate later save can restore a link. Duplicate URLs saved independently converge to one visible item. A concurrent save that a deleting device has yet to observe remains a separate addition.

Mirror changes into a custom zone in the user's private CloudKit database, using the change UUID as the record name. Fetch the zone's feed with pagination, merge changes locally, and upload missing records in bounded batches. Replay is safe and a save in the extension can overlap a foreground sync. Use development signing and provisioning for the App Group and iCloud container. Verify Notes and contact handoffs with the system share sheet on a physical iPhone.

Use synthetic URLs for QA. Verify the ledger and retry behavior with two local stores and an in-memory cloud fixture, then build all targets and record signed-device acceptance separately.


## Multiple lists

Use KI Wishlist’s list and item relationship as the reference. The service source is `057d598fd8313669f2b6b5a0518c78b1e4b359f7` in the separate Wishlist project, as recorded under project checkpoint `574e22160c63dccd724b4c9a65bada03a5365025`. The companion adds an optional person label and keeps its existing link capture, system share exports, and CloudKit sync. The KI service database and companion records have independent storage.

Evolve the existing ledger with list snapshots, an optional list ID on links, and moves that add to the destination and remove source duplicates together. Resolve list snapshots by revision and then change ID so replicas agree after concurrent edits. Read old link records into a stable default list. Group the app’s library by person, provide list detail and management, and let the share extension pick an active list. Verify legacy decode, scope isolation, archived destinations, exports, and convergence before updating the device preview.

## Item details

Map the KI service’s stored item notes to the companion’s optional description. Use the same item form for manual add and edit in the companion. Decode existing companion items with no description, and save edits as a replacement and removal in one change while retaining the logical item ID. Verify manual saves with no URL as well as the share extension path.
