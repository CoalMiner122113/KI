# Storylight companion snapshot contract

**Status** — Draft contract v1

## Envelope and content

Use one `.storylight-snapshot` file per book. Format v1 is a ZIP archive with stored entries, a versioned JSON manifest, structured content and local image assets. The archive holds up to 4,096 entries, with a 256 MiB archive limit, a 24 MiB per-entry limit and at most 2,000 chapters.

| Group | Required information |
| --- | --- |
| Export identity | Format major version, persistent library ID, stable book ID, immutable snapshot ID, increasing per-book export sequence, UTC export timestamp, and source revision or fingerprint. Sequence comes from durable Mac export metadata outside project contents. |
| Book | Title, optional collection ID and title with volume order, valid chapter IDs in order, and preparation coverage for recaps and world facts. A stable ID survives a title change. Scope chapter and entry IDs to library and book. |
| Chapters | Stable chapter ID and order, title, source chapter text, recap where available, ordered assigned scene image references with optional descriptions, and evidence excerpts where eligible. Chapter titles and content carry their reveal chapter. Earlier v1 snapshots can omit source text and descriptions. |
| Wiki | Stable article and fact identifiers where the source supports stable anchors. Carry kind and structured chapter-scoped facts, names and aliases, events for additions or removals, linked entry IDs where known, and evidence references. Give reader-visible labels, links, images and excerpts an explicit reveal chapter, including renamed entities. |
| Evidence | Chapter ID and source locator with excerpt when eligible, origin such as generated or manually entered when known, and review status when known. Use the recorded chapter or passage anchor and a source fingerprint where available. |
| Files and assets | The manifest lists every other archive entry with media type, byte count and SHA-256 digest. Reader-visible scene and reference images have opaque asset IDs and a Mac-issued target ID, owning scope and source revision where the Mac can identify a durable edit target. Source revision identifies the original on Mac even when the exported binary is resized. References resolve within the package. Files carry no Mac filesystem paths. |

## Export on Mac

- Start from the [Storylight library and project service](../014-project-versioning/storylight.md). Use `audiobook-studio/library.py` for collection membership, `world.py` and its verified chapter prefix for chronological world data, and saved recaps and assigned assets for reader content. Derive any flattened article or timeline fields on the Mac from the existing ledger. Use Storylight's stable registry identities and redirects where available. Load older books through Storylight's compatibility path.
- Offer an optional maximum export chapter. Omit later content and associated assets entirely for that export. Inside the exported range, derive every display field from evidence available by its reveal chapter. Exclude entries with unprovable reveal boundaries. A mobile spoiler limit is a presentation control within an installed package.
- Capture a consistent view of the selected book. If the source changes during capture, retry or ask the operator to re-export. Include only valid prepared coverage and report missing parts. Exporting queues no model or render jobs. Keep full source PDFs and audio, unpublished variants, prompts, model configuration, credentials, and operational logs out of the package.
- Bind sequence and snapshot identity to the completed export. Use a persistent counter that handles concurrent exports. Re-exporting an older editorial version is an explicit Mac action that produces a new export sequence. Identify the source revision in the manifest so editorial rollback remains distinguishable from a replayed file.

## Proposed reference-image extension

The [companion follow-up](../021-storylight-companion-reading/spec.md#1-reference-images-from-the-mac) uses v1 article `images` for both character and existing equipment articles. Each eligible image carries `role: reference`, the receiving book’s zero-based reveal chapter, and the original Mac target, owning scope, source revision and collection asset version where available. The exporter resolves explicit book or collection assignments to a stable article ID. The image bytes travel in each book’s package and may be deduplicated within that package. A chapter-limited export excludes future image records and their unreferenced files. The existing optional chapter `recap` field carries a completed, current-source summary and contributes to `recapCoverage`. Earlier v1 snapshots remain readable.

## Import and refresh on iPhone

- Show the source library and book, export date, coverage, and replacement decision before installing a snapshot. Treat packages as untrusted input. Validate the format, supported types, bounded entry count and expanded sizes, identifiers, digests and references. Reject duplicate archive paths, path traversal, symbolic links, undeclared files, and dangling required references. Package digests check integrity. The reader chooses files from their own Mac for provenance.
- Stage content and its search index in app-private storage with device data protection and backup exclusion for replaceable snapshot data. Ensure app data remains usable without iCloud. Activate the verified content and matching index together. On interruption, retain the previous snapshot and discard incomplete staging on recovery.
- Key the active copy by library and book. Reimporting the same snapshot is harmless. Reject older sequence numbers and reject an equal sequence with different content. A newer import is a full replacement, so removed articles, assets and search results disappear together. An unsupported package version leaves the installed copy readable and prompts for a compatible export or app update.
- Keep local reading state outside the package. Restore by stable anchors when possible, honor the visibility limit, and fall back to the nearest eligible chapter or the book overview. If exported coverage shrinks, clamp what the app can display to that coverage without treating previously hidden content as visible.

## Suggestion envelope

Common fields are suggestion schema version, stable suggestion ID, kind, library and book IDs, base snapshot, suggested change, and creation time.

- **Fact correction.** Include article and optional fact ID, evidence locator and optional excerpt, and source fingerprint.
- **Image improvement.** Include image role (reference or scene), stable Mac target ID and owning scope, exact source asset revision, and context such as chapter and scene IDs or a wiki entry ID. Offer the action when the snapshot supplies a durable target. Prioritize the original target and revision on Mac. If the revision changed, show both versions when available and require an explicit choice of base. If the owning target cannot be resolved, leave the suggestion in review until the reviewer resolves it.

Persist outbox entries in protected app storage independently of the imported book. Confirm local save after the outbox write succeeds. Keep the exported payload and ID for retry even if the handoff is interrupted. The Mac generates the receive and review audit record. Repeated IDs with the same payload return the existing inbox item. Repeated IDs with a different payload are rejected. Record the review outcome and resulting Mac revision when applicable.
