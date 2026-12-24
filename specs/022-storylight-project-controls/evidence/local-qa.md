# Storylight project controls verification

Verified on November 25, 2026. The KI specifications were edited from base `275ec691bbe35b45346f0e8e2322747c4e8ad977` and the Storylight service was tested from the working tree based on `610c6ada7981a8662f2115a93eea6e5fda395f5f`.

| Check | Result |
| --- | --- |
| SL-CONTROL-01 | WebKit verified the default closed state, narrow viewport fit, fixed overlay, Escape dismissal and focus restoration, access from My world, and the presence of the existing iPhone export control. |
| SL-CONTROL-02 | The HTTP regression checked the newest valid scene edit and a legacy production in two chapters, preserved previous images, and recorded one project revision. WebKit confirmed a two-scene batch and displayed its result. |
| SL-CONTROL-03 | The HTTP regression excluded stale, missing, portrait and running drafts and checked an invalid selection, a stale revision and an empty retry. WebKit cancelled a preview, reopened the same list, confirmed it and saw the empty follow-up. |
| SL-CONTROL-04 | WebKit verified the side toggle sits outside the header and stays inside a 390 px viewport when expanded. The Shortcuts button and keyboard command both opened the reference. Chapter navigation, Library, Chapters and My world commands worked. Book shortcuts were ignored in the library and keyboard commands were ignored in forms and open dialogs. |

The full Storylight suite passed 88 Python tests using the local runtime with Pillow and pypdf. All five world visibility JavaScript tests passed. `node --check` passed for `library-ui.js`, `reading.js`, and `studio.js`. Browser and HTTP checks used disposable books and loopback servers.

The KI-managed service was restarted after checking Activity. A legacy production marked running predated the previous service process. The restarted service reported ready, and a read-only draft preview responded on its normal local port. Live scene assignment was left to the operator.

For the sidebar toggle and Shortcuts follow-up, all 88 Python tests and five JavaScript tests passed again. `node --check` passed for `library-ui.js`. The normal service port returned both updated frontend files byte-for-byte.

## Reference drafts

- SL-CONTROL-05 passed in the HTTP suite. The fixture covered a saved portrait without appearance text, the newest current portrait edit, older and missing images, stale and running jobs, one project revision, retained portrait history, and an unchanged assigned scene image.
- WebKit verified the portrait thumbnails, cancellation, approval from another World building tab, refreshed character status, and the empty follow-up preview.
- All 89 Python tests, five world visibility JavaScript tests, and syntax checks for `characters.js`, `library-ui.js`, and `studio.js` passed. The KI-managed service was restarted after checking Activity. The live read-only preview responded successfully. No live portraits were approved during verification.
