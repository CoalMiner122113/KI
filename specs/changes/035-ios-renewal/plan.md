# Plan

On 2 January 2027 UTC the operator requested Storylight renewal every six days, with private Tailscale delivery first and paired Xcode as fallback. Keep the existing verified enrollment. Allow explicit signing permission at activation so a change in policy does not require another installation of the same build. Check the deadline on the existing login job cadence, leave time for Safari confirmation and attempt direct delivery immediately if publishing fails or fewer than six hours remain.

The [catalogue delivery procedure](../../015-ios-app-catalogue/device-delivery.md) already covers manual Xcode installation. KI's OpenCode sessions can use the host ios-install skill for private delivery. Add a Mac-only local command for deterministic renewals using a pinned Git revision and owner-only receipts. Use a login LaunchAgent with calendar triggers for wake catch-up. Keep the first install interactive and require explicit activation after verification.

- [Apple Personal Team profiles](https://developer.apple.com/help/account/basics/about-your-developer-account) last seven days from issuance. Read the embedded expiration date for each signed target. Xcode can reuse an existing profile.
- [Xcode pairing](https://developer.apple.com/documentation/xcode/managing-your-simulated-and-physical-devices-in-device-hub) and device reachability govern direct installation. A locked or distant phone may require intervention.
- [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) provides private HTTPS. The Safari path requires confirmation and may fail for Personal Team builds. Keep the installed deadline until direct delivery has been verified.
