# Plan

Adapt the checked-in Savour demo to use the Mac as the single writer. Keep the original React workspace, data model, demo artwork and TypeScript validators. Follow the [independent service pattern](../../004-hub/spec.md#target-architecture-for-independent-services) with a per-user launchd job and a local SQLite database. KI verifies service identity and hands off an authenticated operator session. Savour serves its own versioned device path and MCP endpoint so reading stays independent of KI restarts and model availability.

## Decisions

- The starter content comes from the demo repository. Hosted Sites data and credentials stay in Sites.
- Register the Mac service and iOS scheme in the platform checkout. Keep the [iOS catalogue](../../015-ios-app-catalogue/spec.md) entry in draft with an unresolved dependency until release review. The release commit, catalogue version and installed device build are separate identifiers.
- Expose only the [device route](contract.md) over private HTTPS. Both phone and MCP clients have their own revocable 90-day credentials. The SwiftUI reader validates and caches a full snapshot so it can work while the Mac sleeps.
- Reuse the browser's recipe search and serving rules for MCP. A local stdio bridge supports OpenCode and an optional personal Secure MCP Tunnel. The operator decides which clients to enable.
- Exercise the browser, ownership, release selection, restarts, scope boundaries and Swift reader on disposable data. Record rollout and physical device QA separately.
