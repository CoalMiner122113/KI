# Storylight chapter text reflow

## Outcome

Reading a PDF-backed Mage Tank chapter should feel like reading a book. The reader wraps prose to the available width, starts new paragraphs where the PDF uses indentation or vertical space, and keeps dialogue and stat entries distinct. Opening drop caps belong with their words. Storylight already shows the chapter heading above the text.

## Implementation

- Add a deterministic Python function that compares the PDF layout with the existing extraction. Use layout for line positions and the saved extraction for words and punctuation. Rejoin soft wraps and use the PDF indentation and spacing to recover paragraph breaks. Reconstruct detached drop caps and preserve structural rows in stat sheets and other indented blocks.
- Generate a display version only when the chapter source matches its saved page range and the PDF text accounts for every non-whitespace character, allowing for the displaced drop cap and the heading displayed separately. Report mismatches. Front matter keeps its existing layout because it contains a table of contents and publishing information.
- Store the display text with a digest of the source chapter. Preserve the source PDF, extracted pages, chapter text, chapter ranges, scene passages and artwork, and all summary, analysis, and production records. A source edit invalidates the display version.
- Render the display version in the web reader and new companion snapshots. Match source passages across display paragraphs even when whitespace differs. The application uses the original text when a display version is absent.
- Provide a revision-checked local command with preview and apply modes. Apply it to the original MageTank_1 and MageTank_2 projects. Running it again produces the same result and makes no write when the layout is already current.

## Acceptance

- Synthetic tests cover line wrapping, indented dialogue, page transitions, separate words and fragments after drop caps, stat rows, and mismatches or edited source text.
- Compare the first few chapters, both epilogues, and Book 2 Chapter 1.5 against their source layouts. Verify that all eligible chapters get a display version.
- Confirm source text, saved scene data, and analysis and summary files remain identical after applying. Confirm Storylight serves the new format, renders clean paragraphs, and still highlights the source passage of an existing scene.

## Verify and rerun

With Storylight open, run `python3 storylight/setup/Reflow-StorylightBook.py PROJECT_ID` to preview the updates. Add `--apply` to save them against the current Storylight project revision.

MageTank_1 received 71 layouts and MageTank_2 received 65. The second preview reported zero changes to both books. All 84 Python tests and five existing JavaScript tests passed. A live WebKit check confirmed readable paragraphs and source highlights in both books and checked the Chapter 1.5 stat rows and illustration. File checksums confirmed the source PDFs, images, analysis, summaries, and production files were preserved.
