# Savour service and snapshot contract

## Ownership and process

| Component | Owned source in `platform/ki` | Runtime |
| --- | --- | --- |
| `service/savour` | `services/savour/`, `ki/service_savour.py` and `tests/test_savour.py` | Node 22.13+ with built-in SQLite, supervised by `local.ki.savour`, bound to `127.0.0.1:18770`. |
| `service/ki` | Hub routes, service controls, builder reservations and integration tests | KI operator origin and authenticated handoff. |
| `service/creator` | `ki/creator_catalog.py` and `ki/creator_ios.py` | Registered release history and the companion draft. |
| `ios-app/savour-companion` | `ios/SavourCompanion/` | iOS 17+, shared scheme `SavourCompanion` and bundle `local.ki.savour-companion`. |

The [installer](../../../services/savour/install.py) records the source checkout, Node executable, home, port, active release number, Git commit and append-only array of registered commits. Version numbers are one-based positions in that array. Registration does not load the job. KI verifies the plist, launchd identity, listener PID and address and the `GET /health` response containing service, version, status and commit. Only a ready instance receives an operator handoff. The UI exposes setup before registration. The companion dependency stays unresolved until publication review.

## Surfaces

All client routes return private, uncached results. Data lives in Savour’s owner-only home. The phone and MCP credentials are 32 random bytes encoded as 43 URL-safe characters. Savour stores only their digests. Tokens expire after 90 days. Check the scope, expiry and revocation at each request. Mac sign-in, the private device API and MCP do not share credentials.

| Client | Request | Result |
| --- | --- | --- |
| KI operator | `POST /api/v1/savour-lifecycle/{start,stop,restart}` on KI | Status for the selected job. A foreign listener blocks controls. |
| KI operator | `POST /api/v1/savour/open` on KI | A loopback URL carrying a unique signed fragment, usable once within 45 seconds. The UI clears it before sending the ticket to `POST /api/session` for an eight-hour HttpOnly, SameSite Strict cookie. |
| Mac editor | `GET /api/library`, `POST /api/library` | Library JSON. GET with the current `X-Library-Revision` returns 204. POST takes `revision`, `name` and `arguments`. A transaction compares the revision, validates the edit and advances the revision. A conflict returns 409. |
| Mac editor | `POST /api/photos` and `GET /api/photos/<uuid>` | Browser-encoded JPEG up to 4,000,000 bytes. Save the returned photo path on a recipe. Remove unused referenced photos on edit and abandoned uploads after a day on the next upload. |
| Mac editor | `GET /api/connections` and `POST /api/connections` | List enrollment metadata, set the private host, enroll a named phone or MCP client, or revoke one by ID. Only enrollment returns a token. |
| Phone | `GET /savour-device/v1/library` | An authenticated format 1 library with its stable UUID and revision. |
| Phone | `GET /savour-device/v1/photos/<recipe-id>` with `X-Savour-Photo` set to the snapshot’s photo field | A JPEG or WebP for the current image. A different photo reference returns 409. Fetch only from the enrolled host. |
| MCP | `POST /mcp` on loopback or [stdio](../../../services/savour/mcp_stdio.py) | JSON-RPC 2.0 discovery, initialization, ping and read tools. Notifications get 202 on HTTP. Invalid requests return protocol errors. Invalid tool input returns a tool error. |

## Snapshot format 1

The [TypeScript types](../../../services/savour/lib/recipes.ts) define the library and the [Swift reader](../../../ios/SavourCompanion/Sources/Library.swift) validates it before replacement. The outer object adds `format` and `library`. Snapshot revisions are opaque. This synthetic response illustrates the complete shape.

```json
{
  "format": 1,
  "library": "136e504c-49e0-4ab8-a4c9-2345f08f4072",
  "revision": "first",
  "defaults": {"regular": 2, "mealPrep": 6, "byMeal": {"Lunch": 3}},
  "cookbooks": [{"id": "quick", "name": "Fast suppers", "color": "orange"}],
  "recipes": [{
    "id": "pasta", "title": "Pasta al limón", "photo": "",
    "meal": "Lunch", "cookMinutes": 25, "health": "Balanced",
    "mealPrep": false, "favorite": true, "baseServings": 4, "defaultServings": null,
    "ingredients": [
      {"name": "Basil", "amount": 2, "unit": "cups"},
      {"name": "Salt", "amount": null, "unit": ""}
    ],
    "steps": ["Boil water.", "Toss pasta with herbs."],
    "tags": ["Vegetarian"], "cookbookIds": ["quick"], "notes": "",
    "created": 1700000000000, "updated": 1700000000000
  }]
}
```

A recipe override wins. Otherwise meal prep uses its own default and regular recipes use their meal override or the regular default. Multiply each measured quantity by the chosen servings divided by the original yield. The example opens at three servings with 1½ cups of basil. Unmeasured salt stays unmeasured. Instructions and times stay unchanged. The phone uses a protected, atomic local copy and downloads optional photos separately. A different library ID requires explicitly forgetting the prior copy.

## MCP example

After initialization, `tools/list` returns `list_recipes`, `get_recipe`, `list_cookbooks` and `get_serving_defaults`. The schemas come from the validated browser domain. The MCP handler checks membership before dispatch and only ever reads a snapshot. For the example library the following search finds `pasta`.

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_recipes","arguments":{"query":"limon basil","cookbookId":"quick","limit":10}}}
```

Call `get_recipe` with `{"id":"pasta","servings":6}` to receive the original ingredients and a scaled list with three cups of basil. The two other tools take empty objects. Issuing a write method or presenting a phone token never grants editing rights.
