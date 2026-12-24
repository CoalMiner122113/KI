# Storylight retrieval source review

Reviewed 2026-11-24. KI and the iPhone source were based on `275ec691bbe35b45346f0e8e2322747c4e8ad977`. The Storylight Mac studio was based on `610c6ada7981a8662f2115a93eea6e5fda395f5f`. Both checkouts already had local edits. This review inspected the working trees.

- Mac summaries cover the whole chapter in ordered sections. The cache uses a chapter title and text fingerprint and generation settings. World preprocessing consumes these summaries and saves a chapter-scoped ledger. [Summarizer](../../../storylight/audiobook-studio/summaries.py) · [World ledger](../../../storylight/audiobook-studio/world.py)
- Scene selection uses chapter evidence and chapter-scoped reference state. Production planning for a selected scene already uses its quote, cast IDs, and those characters’ chapter states. [Scene selection](../../../storylight/audiobook-studio/reading.py) · [Production planner](../../../storylight/audiobook-studio/production.py)
- The exporter already includes complete source-matching recaps when available. The iPhone reader currently uses the recap as a fallback when full text is absent. [Mac exporter](../../../storylight/audiobook-studio/companion.py) · [iPhone reader](../../../ios/StorylightCompanion/Sources/ChapterScreen.swift)

## Checks run

From `storylight/audiobook-studio`, `python3 -B -m unittest test_summaries test_world test_companion` passed all 24 existing tests with loopback access. These exercised the baseline, including cached summaries, historical world state, and snapshot export. The proposed retrieval acceptance checks and benchmark are pending. No performance measurements were taken.
