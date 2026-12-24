# Storylight project controls

Project controls open from a labeled toggle on the left edge of the active book workspace. The panel starts closed, overlays the workspace, and keeps the existing save, import, export, feedback, and project location controls available. It can be dismissed with Close, the toggle, or Escape, and closes when leaving or switching books.

The global header has a **Shortcuts** button that opens a keyboard reference from the library and book views. List the implemented combinations for the library, project controls, Chapters, My world, previous and next chapter, and the shortcuts dialog. Book commands operate only where their controls are available. Shortcut handling defers to an open dialog and leaves text entry and form controls alone.

**Approve all scene drafts** previews the latest eligible draft for each scene across the open book. The preview identifies the affected chapters and scenes and includes completed scene edits. Confirm once to assign the listed images. Earlier drafts and previously assigned images remain available in history. Portrait drafts, missing images, in-progress renders, and drafts with outdated inputs are excluded. No render jobs are started. An empty preview explains that there are no eligible drafts. If the book or selected draft list changes before confirmation, show a conflict and let the operator reopen the preview.

**Approve all reference drafts** appears in **My world → World building**. Preview the newest eligible finished portrait or edit per character, or the character's saved draft portrait when no newer eligible render exists. Confirm once to approve the listed references across the open book. A saved image is sufficient for visual approval. Character cards with no image stay in their current state. Skip stale, unfinished and missing images, retain previous versions, and keep assigned chapter illustrations. Equipment image assignments are already reviewed when saved through **Manage reference image**. Reference approval preserves collection ownership and the existing iPhone reveal and export rules.

| ID | Acceptance |
| --- | --- |
| SL-CONTROL-01 | Open and close the sidebar from Chapters and My world, including with Escape. Confirm the workspace stays put, existing controls remain reachable, and the panel fits a narrow window. |
| SL-CONTROL-02 | Preview and approve drafts spanning multiple chapters. Verify the newest eligible draft wins per scene, prior images are preserved, and supported legacy productions are included. |
| SL-CONTROL-03 | Check stale and missing drafts, portraits, work in progress, an empty batch, duplicate requests, and a changed preview or project revision. Verify invalid or cancelled requests make no book changes. |
| SL-CONTROL-04 | Verify the project toggle sits on the side, the Shortcuts button is in the header, the listed commands perform their actions, and book shortcuts are ignored in the library, while editing, and while a dialog is open. |
| SL-CONTROL-05 | From World building, preview and approve saved and rendered draft portraits. Verify one portrait per character, retained versions, exclusions, an unchanged book on cancellation or conflict, and unchanged scene assignments and collection pins. |
