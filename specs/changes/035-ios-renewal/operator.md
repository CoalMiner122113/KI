# Keep a companion signed on one iPhone

Use the KI platform checkout on the Mac. Each of `storylight`, `inventory`, `learning`, `creator` and `wishlist` can be enrolled for one phone. Account limits, capabilities and signing requirements still apply. In particular, check Wishlist's iCloud and extension entitlements with your team. The [Storylight physical trial](evidence/2027-01-02-enrollment.md) verified that an in-place reinstall preserved the library and reading progress. The [Inventory trial](evidence/2027-01-02-inventory.md) verified that the phone refreshed its existing copy after reinstalling. A renewal with a later expiry still needs verification.

## Check status

```sh
python3 ki_ctl.py ios status
```

This reads local receipts only. A deadline is the earliest signed profile expiry from the last Xcode install KI verified. A different manual installation can make the receipt stale. Re-enroll after changing releases or phones. KI never infers an installed expiry from a simulator, a cached build or the private page.

## Verify the first install

1. Use a Mac with Xcode, an active development identity, the intended Apple account and the host `~/.local/bin/ios-install` command. In KI's shell-enabled OpenCode session the matching skill is **ios-install**. Its `status` command checks the private site. Scheduled renewals use the executable directly.
2. Pair the intended iPhone with Xcode, initially over USB. Enable [Developer Mode](https://developer.apple.com/documentation/xcode/enabling-developer-mode-on-a-device), unlock the phone and confirm that Xcode sees exactly one eligible physical iPhone. Confirm its name in Device Hub. Back up important app data before a first trial.
3. Review the source commit and app version. The command below shows the checkout revision. Use that full hash only if the committed app is the release you want. Uncommitted project edits and local signing files are excluded. Verify the target's team ID locally in Xcode.
4. From an interactive terminal run the enrollment command for the intended app. Replace the example hash placeholder. The optional `--provision` flag permits Xcode to contact Apple and update signing assets on this build and future renewals. Without it, Xcode must have suitable profiles already. KI never requests automatic device registration.

```sh
git rev-parse HEAD
python3 ki_ctl.py ios enroll storylight --revision REVIEWED_FULL_COMMIT_SHA --provision
```

Enter the team ID and phone name privately. Typing `INSTALL` authorizes a signed Release build and in-place installation now. KI verifies the tool result and reads back the installed bundle, version and build. Launch the app yourself and check that a synthetic saved item survived. Check the reported expiry. Enrollment leaves scheduling off. Stop here if anything is wrong.

## Turn on renewal

The operator selected the same policy for Storylight and Inventory. Substitute `inventory` for `storylight` in the commands to manage Inventory. Each app uses its own source revision, receipt and signing deadline.

```sh
python3 ki_ctl.py ios enable storylight --interval-days 6 --tailscale-first --provision
```

Check the printed options before typing `ENABLE`. The command verifies the installed version and private site. It uses the existing enrollment without reinstalling the app at activation. The `--provision` flag authorizes Xcode to update signing assets with Apple when a build is due. A new profile is subject to Apple's approval.

- **Timing.** The Mac checks at login and at 00:15, 06:15, 12:15 and 18:15 local time. [macOS catches up on a missed calendar trigger after sleep](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html). Leave the Mac logged in. The first check after six days from the verified installation starts renewal, or sooner if only one day remains on the earliest signed profile. The check itself does not rebuild an app outside the window.
- **Signing.** KI builds from the pinned source and requires a later expiry, the same signing team, phone, bundle, version, build and extensions. If Xcode reuses the old profile, KI alerts the operator and retries on the next check. Check automatic signing and account status if this persists.
- **Tailscale first.** KI uses ios-install to publish the signed build to the owner's existing private page. Open the iPhone Builds bookmark in Safari while on the owner's Tailscale account, tap **Install** and confirm. Keep the Mac awake. Run `"$HOME/.local/bin/ios-install" status` locally for the verified link. Personal Team installation can require a direct connection to Xcode.
- **Xcode fallback.** If private delivery fails or at most six hours remain, KI tries a paired Xcode install immediately when reachable. Otherwise it waits until the next check. Safari supplies no verified installation receipt to KI. Even after a successful Safari update, the next check can reinstall the same version in place to verify renewal. The installed deadline advances only after Xcode confirms installation and KI reads the version back. Reconnect the enrolled phone and unlock it if necessary.
- **Other policies.** Without an interval, renewal starts 48 hours before expiry. Omitting both delivery flags keeps delivery on Xcode alone. Use `--tailscale` for Xcode first with private delivery if unreachable. Each app has its own enrollment and job.

Use these commands to retry and inspect the latest result. A retry within the renewal window can sign, publish or install through the authorized routes.

```sh
python3 ki_ctl.py ios run storylight
python3 ki_ctl.py ios status
```

## Pause or change the release

```sh
python3 ki_ctl.py ios disable storylight
```

This stops the app's renewal job. The phone app, the hosted copy and private records remain. To change the approved release, phone or provisioning permission, disable and re-enroll. To change fallback permission or pick up new scheduler code, disable and enable again. Each job uses a private copy of the runner and source archive under `~/Library/Application Support/KI/ios-renewal/`. Keep that directory private. Never attach its contents to evidence.
