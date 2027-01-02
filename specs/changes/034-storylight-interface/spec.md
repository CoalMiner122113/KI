# Storylight on iPhone in the KI interface

Apply the hub’s narrow-screen layout to `ios-app/storylight-companion` in platform/ki. This is a presentation revision of [the offline companion](../../016-storylight-companion/spec.md) and [the adaptive reader](../../021-storylight-companion-reading/spec.md). Preserve the Mac as the content owner, snapshot v1, the independent outbox and the existing iPhone identity.

| ID | Acceptance | Verification |
| --- | --- | --- |
| SLUI-01 | Library and Feedback use KI’s forest navigation, visible selection, light and dark surfaces, accessible controls and local appearance choice. A first import explains the Mac handoff. Keep collection order, export date, coverage and removal. | Inspect the empty and populated library and outbox on a simulator with synthetic exports. Check large text and both appearances. |
| SLUI-02 | Open a book in World or go directly to a safe reading place. Scope all titles, search, photos, filters, bookmarks, resume links and sources to the spoiler limit. Keep the current limit visible and confirm future chapter reveals. | Check a two-chapter fixture, lower its limit after reading ahead, relaunch and inspect the library and book. |
| SLUI-03 | Keep scene and chapter navigation, source return, text and image controls, summaries, feedback saving and explicit sharing reachable in the new layout. | Exercise the simulator reader, article and feedback flows and run the exporter-to-reader checks. |
| SLUI-04 | Preserve the bundle ID and signing configuration for an in-place iPhone update. Keep app distribution separate from book transfer and KI releases. | Build the shared scheme, check iPhone signing via ios-install and report hosting, installation and launch separately. |
