# Storylight Companion implementation plan

**Status** — Proposed

## Mac export

Use Storylight's existing on-Mac project readers, chapter ledger, and saved assets to build the snapshot. Add an **Export for iPhone** action to the Storylight book menu with an optional chapter cutoff and a preview of prepared coverage. Start with a synthetic two-volume library that has a renamed character, an alias, a lost item, an assigned image, a pending image, and a partly prepared book. Confirm existing chapter and entity anchors before finalizing format v1. Add durable export metadata outside the canonical book directory for identities the studio does not already persist. Keep the existing project and portable export formats intact. Capture the source revision and produce a fixture with a removed entry to exercise refresh.

## Native iPhone reader

Start a SwiftUI app in a canonical checkout linked to the Storylight Creator project. At implementation planning, confirm the target iPhone, supported iOS range and local signing setup. Build the local document import, validation, atomic snapshot store and typed read model first. Index only eligible content for each book's selected spoiler limit. Use the same visibility predicate for search, recaps, links and imagery. Add Library, World and Chapters navigation from the validated read model. In Chapters, give the scene gallery and scrollable text pane equal space and keep their geometry fixed when text is hidden. Persist text visibility, reading position and selected scene locally. The first release has no network service dependency or project write client.

## KI integration and verification

Register the draft in the [iOS App Catalogue](../015-ios-app-catalogue/spec.md). Pin the export-capable Storylight service release when it has passed QA. Record the checked iPhone build, snapshot format, approved spec and dependency pins under the app entry. The export and reader can be developed while the catalogue UI is in progress.

Run Storylight's existing library, world and project regressions in the service checkout along with the new exporter checks. Run the companion's Xcode tests for validation, atomic refresh, spoilers and navigation using the same synthetic fixtures. Include a chapter with multiple scene images in the reader checks. Test one full handoff on a physical iPhone with internet and cloud access unavailable. Record commands, tested commits, fixture IDs, expected and observed behavior and device details in this feature's `evidence/`. Use a disposable library for automated checks.

## Follow-on review

Use one Mac inbox and on-device outbox for fact corrections and image improvements. Route image improvements to the existing scene or portrait editor where supported. For other reference assets, confirm the owning asset editor can preserve a separate preview and require explicit publication before enabling the action. Walk through a changed scene version and a shared reference used in multiple places.
