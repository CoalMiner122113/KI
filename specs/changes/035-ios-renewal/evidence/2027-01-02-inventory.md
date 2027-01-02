# Inventory signing renewal on the paired iPhone

On January 2, 2027, the operator requested the existing Storylight renewal policy for Inventory. The iPhone release remains [Inventory 0.1.0 (1)](../../037-inventory/evidence/2027-01-02-delivery.md) at `platform/ki@3518cb573ec6da66acb20f2a0b13bb39b344e186`. The Mac used `platform/ki@5ab4d06fc831f07bfe6a16e04a0a9356b7ae204e` plus the Inventory registration in `ki/ios_renewal.py`. The installed runner's SHA-256 is `ebdcaed7028bcdb175fc192ba6829fac179a17abde5b8d8636f119be4fa89c01`.

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| IR-01 | platform/ki | `git status --short --branch` and `ki.ownership.resolve` | Exit 0. KI and the Inventory app resolved here. Main was five commits ahead with separate Budget work in progress. |
| IR-01 | platform/ki | `git diff --exit-code 3518cb573ec6da66acb20f2a0b13bb39b344e186 --stat -- ios/InventoryCompanion` | Exit 0. Unchanged app sources. The archived registry resolved the shared InventoryCompanion scheme. |
| IR-01, IR-02, IR-03, IR-04, IR-05, IR-06 | platform/ki | `python3 -B -m unittest discover -s tests -p test_ios_renewal.py` | Exit 0. All 21 passed including an independent Inventory job with the Storylight schedule. |
| IR-01, IR-02, IR-03, IR-04, IR-05, IR-06 | platform/ki | `/usr/bin/python3 -B -m unittest discover -s tests -p test_ios_renewal.py` | Exit 0. All 21 passed under the login job interpreter. |
| IR-06 | Temporary clone of the Mac revision plus the runner and its test | `python3 -m unittest discover -s tests` | Exit 0. All 242 passed in 57.036 seconds. |
| IR-01, IR-04, IR-05 | Mac | `~/.local/bin/ios-install status`, paired phone and installed app queries | Exit 0. Private service available. One eligible iPhone matched the Storylight enrollment. It already had Inventory 0.1.0 (1). No previous Inventory receipt or job. |
| IR-01, IR-03, IR-04, IR-06 | platform/ki | `python3 -B ki_ctl.py ios enroll inventory --revision 3518cb573ec6da66acb20f2a0b13bb39b344e186 --provision` | Exit 0. Verified the signature, team, bundle, device coverage and in-place install. Read back 0.1.0 (1). The profile expires January 9 at 17:08:40 UTC. Scheduling was still off. |
| IR-04, IR-06 | Mac | `xcrun devicectl device process launch --device "$PHONE" --terminate-existing local.ki.inventory-companion` and `devicectl device info files` through the device helper | Exit 0. The existing cache file survived and its modification time advanced after launch. Only file metadata was checked. |
| IR-01, IR-02, IR-05, IR-06 | platform/ki | `python3 -B ki_ctl.py ios enable inventory --interval-days 6 --tailscale-first --provision` | Exit 0. Rechecked the installed app and private service. Enabled only Inventory with the same policy, team and phone as Storylight. |
| IR-01, IR-02 | Mac | `launchctl print "gui/$(id -u)/local.ki.renew.inventory"` | Exit 0. Loaded, one run, last exit 0. Plist matched login and 00:15, 06:15, 12:15 and 18:15 local checks. Private runner matched tested source. The stored archive and receipt digest matched a fresh export. Folder mode 0700, receipt, runner, archive and plist 0600. |
| IR-01, IR-02 | Mac | `launchctl print "gui/$(id -u)/local.ki.renew.storylight"` | Exit 0. The independent Storylight job remained loaded with its existing schedule. |
| IR-02, IR-05 | platform/ki | `python3 -B ki_ctl.py ios status` | Exit 0. Both jobs scheduled. Inventory's initial check at 17:25 UTC was outside the window. No private build published. |
| IR-06 | platform/ki | `python3 scripts/check_specs.py --strict specs/changes/035-ios-renewal specs/changes/037-inventory` | Exit 0. No warnings or errors. |

The one-day margin opens the window January 8 at 12:08:40 EST. The first regular check inside it is January 8 at 12:15 EST. A later signed expiry, due-time delivery and wake catch-up remain unverified on the physical device. Safari may require confirmation. KI advances the installed expiry only after Xcode verifies installation. The Inventory connection token has its own deadline.
