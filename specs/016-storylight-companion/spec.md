# Storylight Companion for iPhone

**Status** — Reader and feedback revision 0.3 · **App ID** — `storylight-companion`

The [proposed companion follow-up](../021-storylight-companion-reading/spec.md) supersedes the fixed-pane layout on adoption and extends World imagery and chapter recap controls. The requirements below describe the reader and feedback revision.

## Outcome

Open a Storylight book on iPhone, look up a character or piece of equipment, catch up on a chapter, and follow links through the world without spoiling later chapters. Read the downloaded material when the Mac is asleep or the phone is offline.

The draft uses **Storylight Companion** as the working name and treats **Storybook** as the reading experience backed by the existing Storylight Mac project. Confirm the naming and source at spec review.

## First release

- **Library.** Import a reading snapshot from a Mac via AirDrop or a local file. See standalone books and collection groupings, the active snapshot date and prepared chapter range, and reopen the last place you browsed. Each snapshot covers one book. The reader can remove a local copy.
- **World.** A book opens to its wiki. Browse Characters and Equipment, search names and aliases, and open an article with a short description or source-backed facts, approved reader-facing reference images when available, related entries, and chapter appearances or equipment changes when supported by the source. Use links to move between entries and chapter recaps, and bookmark an article for quick return. Admit additional categories when Storylight can supply structured, source-backed entries for them.
- **Chapters.** Read the actual chapter text from the Mac source, with assigned illustrations and wiki evidence links. Older snapshots can show their recap until refreshed. Tap a scene image to open its detail view and expand or collapse **Scene description**. A source link opens the relevant chapter and excerpt and supports returning to the article. Audiobook playback and generation controls are deferred.
- **Chapter layout.** Divide the reader area below navigation into equal halves. The upper half holds the current scene image, with swipe and accessible previous/next controls when the chapter has several images. The lower half holds independently scrollable text and a **Hide text** control. Swipe horizontally in the lower half or use the previous/next chapter buttons to change chapters. Moving beyond the spoiler limit requires confirmation. With text hidden, the image stays in the upper half and **Show text** remains in the lower half. Restore the same scene and text position when toggling, and remember the setting per book on the device. A source link respects the setting and brings the excerpt into view when the reader selects **Show text**. World articles retain their own reading layout.
- **Spoilers.** Set a per-book spoiler limit using **Through chapter…**. First import starts at the opening chapter or earlier if the export stops before it. Raising the limit is explicit. Search, aliases, related links, portraits, recaps and previews follow that limit. A selected chapter beyond the limit prompts for confirmation before revealing its content. Restore the same limit and reading place after restart. Importing a newer snapshot never advances the limit.
- **Mobile behavior.** Keep book navigation within reach and give articles a single-column reading layout. Support Dynamic Type and VoiceOver, including meaningful image descriptions when available, and preserve context when returning from search or a source.

## Authority and transfer

- Storylight on the Mac owns the book library, source content, preparation, generated summaries and world facts, review state, and assigned artwork. KI and its Mac services run inference, evidence extraction and image rendering. The phone stores and presents snapshots, searches prepared fields, and manages its own reading state.
- Storylight explicitly exports selected material as a versioned snapshot. The first release uses a local file handoff with no account, cloud storage dependency or live network session. Re-export and import to refresh. The app shows the date of its installed copy and any available preparation limits. A phone cannot determine whether an offline copy matches the Mac's current state.
- A snapshot contains reader-facing content only. Include assigned images and eligible excerpts, with editorial status where Storylight can verify it. Label generated facts as such when review status is unavailable. A source citation identifies the underlying passage even when the entry is generated. Leave pending illustrations and preparation controls in the Mac studio.
- The Mac receives only suggestions the reader explicitly shares. Reading position, spoiler settings and bookmarks are device-local. Removing a copy clears its content, index and reading state. See the [snapshot contract](contract.md) for identity, validation and refresh behavior.

## Feedback

Use one offline outbox for **Suggest correction** on a wiki fact and **Suggest improvement** on a reference or scene image.

1. On iPhone, save to the on-device outbox as soon as the reader taps **Save suggestion**, even when the Mac is asleep or unreachable. For a fact, keep the source locator and excerpt if available. For an image, collect a short description of the desired change and bind it to the displayed reference or scene, its exact asset revision, and its book context. **Saved on iPhone** survives app relaunch, snapshot refresh and removal of the downloaded book.
2. When the Mac is available, the reader explicitly exports the saved suggestions for AirDrop or local file handoff. Keep the outbox copy available for retry. **Exported** means the phone prepared the file. Receipt and review status are recorded on the Mac. Storylight imports the file into its review inbox and uses the stable suggestion ID to deduplicate retries. If the Mac's target changed or disappeared, the reviewer sees the original context and resolves it manually.
3. Review wiki notes alongside the captured original text and excerpt in the Mac inbox, then apply edits through the owning Mac editor. For a scene or a book-owned reference, **Tweak image** pre-fills the suggestion in the existing editor. If the image changed, confirm using the current base. Review shared references through the collection’s reference assets. Importing or opening the suggestion starts no render. The next snapshot carries the published result after explicit Mac assignment.
4. Evaluate a private KI connection only if local file handoff proves too cumbersome. Any later transport should require scoped device authentication, project-scoped reads or suggestion submission, and Mac-side deduplication and review. It should carry the same snapshot or suggestion contracts and preserve offline reading. Keep the studio and its general API on loopback.

The Mac inbox accepts notes for manual wiki review and opens the existing image editor for book-owned images with a matching target. Shared collection references and unresolved targets are reviewed through their owning Mac tools. Direct canonical edits and bidirectional progress reconciliation require a separate design.

## Acceptance

| ID | Check |
| --- | --- |
| SL-IOS-01 | Export a prepared book on the Mac and import it on an iPhone. In airplane mode with the Mac unavailable, relaunch, search an alias, open a wiki article, follow a related entry and chapter source, and resume at the saved place. |
| SL-IOS-02 | With a chapter 2 limit, search for an alias first revealed in chapter 3 and check every surface, including an earlier article's renamed heading, linked entries, portrait and recap previews. Reveal chapter 3 explicitly, then lower the limit and verify those details are hidden again. |
| SL-IOS-03 | Import a newer snapshot that adds and removes material. Preserve local reading state where the target still exists. Fall back to a visible book or chapter when it does not. Duplicate, older, invalid and interrupted imports leave the active snapshot usable. |
| SL-IOS-04 | Import a partially prepared book, a standalone book, and two books in one collection. Show coverage and missing data, preserve volume order when grouping, and keep overlapping article IDs scoped to their own book. |
| SL-IOS-05 | Compare Mac project contents and jobs before and after export, import, browsing and local removal. Observe no project writes or new processing jobs. Inspect the package for excluded drafts and private operational data. Verify end-to-end use with cloud and internet access unavailable. |
| SL-IOS-06 | Run library, search, article and source navigation on a physical iPhone at the largest accessibility text sizes and with VoiceOver. Verify reading and gestures remain usable and artwork has accessible context. |
| SL-IOS-07 | Save with the Mac unavailable, reopen the outbox after app relaunch and book removal, and retry a failed handoff. Verify the retry creates one Mac inbox item. |
| SL-IOS-08 | On iPhone, open a chapter with several scenes, swipe between them, scroll the lower pane, and hide and restore text. Verify the two halves stay the same size, scene and text position persist, and a source link opened with hidden text reveals the intended excerpt when requested. Repeat with VoiceOver and large text. |
| SL-IOS-09 | Import an offline reference improvement and scene improvement, including an image changed on Mac. Verify book-owned images open the owning editor and prompt before editing a changed image. Verify shared references are identified for manual review. |
| SL-IOS-10 | Import a new snapshot and compare the lower pane to the Mac’s chapter text. Tap a scene and expand its description. Swipe in the lower pane to move between chapters and confirm that an unseen chapter presents the spoiler prompt. Open feedback from a wiki entry or scene, save offline, and import the feedback on Mac twice. Verify one inbox item and no project edits or queued renders. |
