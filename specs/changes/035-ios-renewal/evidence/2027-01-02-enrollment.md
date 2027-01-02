# Storylight 0.4.0 physical enrollment

Mac verification on 2 January 2027 UTC, Xcode 27.3. The operator authorized a local Storylight commit, signing and in-place installation on the connected iPhone. No push, provisioning updates, publication or scheduling. This supersedes the earlier read-only preflight for Storylight.

The enrolled local commit has the same Git tree as `platform/ki@5c082c6c0681489ea555eb853986c73dc6537ca5`. The fixture source was `services/storylight@610c6ada7981a8662f2115a93eea6e5fda395f5f` for synthetic fixtures. The 035 runner was an uncommitted working-tree change at enrollment. The app source fingerprint matched the [034 Mac review](../../034-storylight-interface/evidence/2027-01-02-mac.md). The previous platform revision contained build 3 and was excluded.

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| IR-01 | platform/ki | `git status --short --branch` | Exit 0. Started on main with 034, 035 and unrelated handoff files. Only the 19 Storylight and 034 files went into the local commit. |
| IR-01 | ios/StorylightCompanion | Run the SHA-256 source fingerprint command recorded in the 034 review | Exit 0. Exact match. |
| IR-01 | platform/ki | `git diff --cached --check` | Exit 0 before the 034 commit. |
| IR-06 | platform/ki | `python3 -B "$HOME/Developer/KI/services/storylight/audiobook-studio/test_companion.py" --fixtures "$D/fixtures"` | Exit 0. Used an empty temporary D. |
| IR-06 | platform/ki | `xcrun swiftc -module-cache-path "$D/cache" "$S/Snapshot.swift" "$S/Library.swift" "$APP/QA/SnapshotChecks.swift" -o "$D/snapshot-checks"` | Exit 0. APP was ios/StorylightCompanion and S was its Sources directory. |
| IR-06 | platform/ki | `"$D/snapshot-checks" "$D/fixtures"` | Exit 0. References, independent volumes, spoiler limits, recap modes, legacy state, refresh and feedback passed. |
| IR-01, IR-03 | platform/ki | Check `ios_renewal.phones()` and `installed(record)` | Exit 0. One connected physical iPhone with Developer Mode enabled and Storylight 0.4.0 (4) before install. |
| IR-05 | platform/ki | `"$HOME/.local/bin/ios-install" status` | Exit 0. Existing private site reachable. No new upload or Safari installation. |
| IR-02, IR-03 | platform/ki | Use `ios_renewal.snapshot`, `build` and `inspect` with the pinned revision, existing signing team and provisioning updates disabled | Exit 0. The signed Release matched the bundle, phone, team, version and build. The expiry matched the prior signed archive. This established a baseline without extending its expiry. |
| IR-04, IR-06 | platform/ki | `ios_renewal.deliver(record, app, first=True)` with the validated signed app | Exit 0. Xcode reported installation for the intended bundle and the device returned 0.4.0 (4). No uninstall. |
| IR-01, IR-02, IR-04 | platform/ki | `python3 -B ki_ctl.py ios status` | Exit 0. Verified baseline expires 2027-01-09 03:55 UTC. Renewal window begins 2027-01-07 03:55 UTC. Scheduling, automatic provisioning and fallback off. |
| IR-01, IR-06 | platform/ki | Independently read `installed(record)`, compare stored archive hash with a fresh snapshot, check file permissions and job absence | Exit 0. Build 4 verified. Archive matched. Folder 0700, archive and receipt 0600. No login job loaded or saved. |
| IR-06 | platform/ki | `python3 scripts/check_specs.py --strict specs/changes/034-storylight-interface specs/changes/035-ios-renewal` | Exit 0. No warnings or errors. |

### Operator verification

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| IR-04, IR-06 | Physical iPhone | Open Storylight after the in-place installation and check the library and reading progress | The operator confirmed successful launch and preservation of both on 2 January 2027 UTC. No personal content was collected. |

This completes the supervised physical installation check. It did not test a due renewal, later expiry, wake trigger or private fallback. The initial enrollment left provisioning and scheduling off.
