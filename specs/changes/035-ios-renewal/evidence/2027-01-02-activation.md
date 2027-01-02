# Storylight renewal activation

On 2 January 2027 UTC the operator confirmed the [supervised installation](2027-01-02-enrollment.md) preserved the library and reading position. The operator reported successful Tailscale delivery and requested renewal every six days with Xcode as fallback. This supersedes the earlier scheduling hold. Storylight 0.4.0 (4) remains pinned to the original local commit. The public commit `platform/ki@5c082c6c0681489ea555eb853986c73dc6537ca5` uses the GitHub no-reply identity and has the identical tree `d237304075b399b4011ee7979cb06f598450943c`. The Mac job uses a private copy of the 035 working-tree runner. Activation retained the verified installation and gave Xcode permission to update signing assets during future builds.

| Criteria | Working directory | Command or check | Result |
| --- | --- | --- | --- |
| IR-01, IR-04 | platform/ki | Compare the receipt digest, saved source and fresh export of the pinned commit. Query the enrolled physical iPhone with `ios_renewal.installed` | Exit 0. Source matches and the enrolled phone returned 0.4.0 (4). |
| IR-01, IR-02, IR-03, IR-04, IR-05, IR-06 | platform/ki | `python3 -B -m unittest discover -s tests -p test_ios_renewal.py` | Exit 0. 20 passed including publication first, later direct delivery, immediate fallback on failure, and short-window handling. |
| IR-01, IR-02, IR-03, IR-04, IR-05, IR-06 | platform/ki | `/usr/bin/python3 -B -m unittest discover -s tests -p test_ios_renewal.py` | Exit 0. 20 passed with the job interpreter. |
| IR-06 | platform/ki | `HOME="$(mktemp -d)" python3 -B -m unittest discover -s tests` | Exit 0. 221 passed in 54.312 seconds, zero failures, errors or skips. |
| IR-01, IR-02, IR-05, IR-06 | platform/ki | `python3 -B ki_ctl.py ios enable storylight --interval-days 6 --tailscale-first --provision` | Exit 0. Verified the device and private site and enabled only Storylight. |
| IR-02, IR-05 | platform/ki | `launchctl print "gui/$(id -u)/local.ki.renew.storylight"` | Exit 0. Job loaded, one run, last exit 0. Saved plist and standalone runner matched the tested schedule and source. |
| IR-01, IR-02, IR-05 | platform/ki | `python3 -B ki_ctl.py ios status` | Exit 0. First run at 04:50 UTC was outside the window. No new build, upload or install. Creator, Learning and Wishlist stayed off. |
| IR-06 | platform/ki | `python3 scripts/check_specs.py --strict specs/changes/035-ios-renewal` | Exit 0. No warnings or errors. |

The window opens January 7 at 22:55 EST. The first ordinary check inside it is January 8 at 00:15 EST. The existing profile expires January 8 at 22:55 EST. A later signed expiry, private publication in a due run, subsequent fallback and catch-up after sleep remain unverified on the physical device. A Safari install has no receipt in KI and may be followed by an in-place Xcode reinstall.
