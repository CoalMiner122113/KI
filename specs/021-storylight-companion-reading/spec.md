# Storylight Companion reference images and chapter reading

**Status** — Implemented in the Mac studio and iPhone working trees. [Local verification](evidence/local-qa.md)

The companion can show book and collection reference artwork offline, make image-bearing characters easy to find, and give readers control over chapter text, recaps, and scene artwork. The KI-managed Storylight Mac service owns content and export. The iPhone displays the imported snapshot and owns reader preferences.

## 1. Reference images from the Mac

- Export approved, explicitly assigned reference images for Characters and Equipment articles. Equipment includes the World weapon and armor entries available today. Open an article on iPhone to see its eligible images, with a readable label and accessible description where the source supplies one.
- Retain book-owned references and share collection-owned references between volumes. On the Mac, assign a specific approved collection asset version to the destination book’s character or item article. Assignments use stable book and article IDs, so an alias or identical name cannot attach an image to another record. An editor can leave earlier volumes pinned when publishing a new version. A scene-only reference stays with its scene until explicitly assigned to a World article.
- An image reveals at the latest of the article’s first visible chapter, the assignment’s reveal chapter in the destination book, and the approved asset’s source reveal for a same-volume asset. Cross-volume use requires a source in an earlier volume of the same collection and an explicit destination assignment. Revalidate eligibility if membership or order changes. Preserve the legacy full-book, final-chapter fallback for approved character portraits with unknown reveal timing. New item assignments require an explicit reveal. Exclude drafts, unassigned references, and later-volume assets.
- Package each book’s eligible artwork with its snapshot. The phone can import, read, refresh or remove either volume independently. A chapter cutoff excludes later reference records and image files unless another eligible record uses identical bytes. A full snapshot may include later artwork, which the phone reveals only at the local spoiler limit. Support existing image feedback when the image has a durable Mac target and retain that target’s asset revision.

## 2. World filter and indicator

- Add **Characters with reference images** to World. It filters the Characters section and combines with name and alias search and **Bookmarks only**. Equipment keeps its current search and bookmark behavior. Show an empty result for the Characters section when the filter matches none.
- Show a photo icon on both Character and Equipment rows when at least one reference is visible at the current spoiler limit. VoiceOver announces “Reference image available.” Use the same eligible images for the row, character filter, and article. Raising or lowering the limit and refreshing the snapshot update all three together.

## 3. Chapter panels

- With both panels visible, show scene images above scrollable chapter text. **Hide text** expands the image panel to use the available reading area. **Hide image** gives the text that area. Keep the restore controls in reach in either mode. Disable hiding the last available panel.
- A chapter with no assigned scene image opens with its image panel collapsed and no empty gallery space. Moving through it leaves the reader’s image preference intact for illustrated chapters. A chapter with neither image nor readable text shows a short availability message.
- Remember text and image visibility per book. Preserve the selected image and reading position when switching layouts. Retain gallery swipe, image detail, and accessible navigation controls. Chapter navigation keeps the existing spoiler confirmation. A World source link keeps the user’s prior preference and can reveal its excerpt with **Show text** if text was hidden.

## 4. Chapter summaries

- Generate chapter summaries through the Mac’s existing **Generate / resume summaries only** or **Preprocess / resume book** workflow. Export completed, nonempty summaries for the exact current chapter source in the existing `recap` field. Prefer the eligible summary associated with the current world ledger and otherwise use the latest eligible cached summary. Report coverage as the number of exported chapters with a summary and show mode availability in each chapter. Export reads saved material and queues no inference.
- Offer **Full text** and **Summary** when both are available. Start in Full text for a new reader, remember the preferred mode locally per book, and restore the chapter’s reading position for each mode when available. If a chapter has only one, show it with an availability label and retain the preferred mode for chapters with both. Display a useful empty state for earlier snapshots missing both fields.
- A World source jump temporarily presents the relevant excerpt and corresponding text mode when available. The reader can return to the article with their mode and position preserved. Summary text and previews follow the same chapter spoiler rule as full text.

## Acceptance

| ID | Check |
| --- | --- |
| SL-READ-01 | Export a standalone book with an approved portrait and item image, a draft and a scene-only asset. Verify the approved World attachments display offline, retain their Mac identities, and excluded records have no World image or indicator. |
| SL-READ-02 | Export two volumes with different local IDs and one shared asset version, a later version, and a same-name unrelated record. Verify explicit reuse, preserved pins, independent offline imports, and cutoff and volume-order exclusions. Refresh after changing an assignment and confirm the previous image disappears when it is no longer eligible. |
| SL-READ-03 | Search an alias and combine with bookmarks and the character photo filter. Verify Equipment still follows search and bookmarks and shows its image icon. Raise and lower the spoiler limit and verify the filter, indicators, and image detail in sync, including through VoiceOver. |
| SL-READ-04 | On a chapter with two images, hide and restore text and imagery, then navigate through an image-free chapter. Verify the available pane expands, restore controls stay reachable, and the selected image and text position survive. Relaunch, repeat at accessibility text sizes, and test a source jump and spoiler confirmation. |
| SL-READ-05 | Export chapters with both modes, text only, a stale or incomplete recap, and a legacy recap-only snapshot. Verify cache selection and coverage, mode fallback, separate scroll positions, and source jumps in both modes. Confirm no extra jobs launch on export and the new reader imports existing v1 packages. |
