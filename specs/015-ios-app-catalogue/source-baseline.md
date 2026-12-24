# Storylight Companion source baseline

| Component | Source |
| --- | --- |
| `ios-app/storylight-companion` | [Storylight Companion](../../ios/StorylightCompanion/README.md) in the KI commit containing this record. Development build 0.2.0 (2), snapshot format 1. |
| `service/storylight` | Commit `610c6ada7981a8662f2115a93eea6e5fda395f5f` in the separate Mac Storylight repository at `KI/storylight` on this Mac. It contains snapshot export, chapter text and scene descriptions, and feedback import. |

To compare the checked-out versions, run `git log -1 --format=%H -- specs/015-ios-app-catalogue/source-baseline.md` and `git -C storylight rev-parse HEAD` from the KI root. A fresh KI clone requires a separate Storylight checkout at `storylight/`. Obtain the pinned commit from the existing local Mac checkout while it is ahead of its remote.

This source pairing records the local development baseline. Catalogue publication requires its own release evidence and service release pin.
