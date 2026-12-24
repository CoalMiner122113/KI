# Creator Companion verification

Verified on November 28, 2026 with Xcode 27.2 (27B52). The Mac service and app came from the KI working tree based on `275ec691bbe35b45346f0e8e2322747c4e8ad977`. The app is Creator Companion 0.1.0 (build 1), bundle ID `local.ki.creator-companion`, with an iOS 17 minimum.

| Check | Observed result |
| --- | --- |
| CC-01 | The app built for the iOS 27.2 simulator and for physical iPhone. It installed and launched on the simulator. A WebKit fixture loaded the bundled reader and verified headings, tables, an actual Mermaid image, malformed diagram fallback and inert HTML. The API fixture opened the original Markdown for an earlier revision. |
| CC-02 | A disposable KI instance accepted revision and project notes, returned one receipt for an identical retry, rejected collisions and unknown revisions, and preserved notes across a database reopen. The Swift connection code decoded the project and spec responses and received the same feedback receipt on retry. The Mac WebKit walk-through opened the incoming note and followed its link to the earlier revision. |
| CC-03 | The installed hub serves a dedicated loopback device listener through the existing private Tailscale Serve hostname. An enrolled test device read the catalog. Unauthorized and revoked requests returned 401 and the operator route returned 404 from the private hostname. Temporary credentials were revoked. The fixture also verified expiration and wrong-origin rejection. |
| CC-04 | Feedback left the project record, approvals and job state unchanged. The existing Learning path still returned its authentication response under the same hostname after the rollout. |

`python3 -m unittest discover -s tests` passed all 95 tests. Node syntax checks passed for the three edited JavaScript sources. `git diff --check` passed.

The changed Mac source manifest SHA-256 is `54e174f31fa56d8405a53770cc5c723b38e795813c3ddad663334b5bdc1ba465`. The native app source and renderer JavaScript manifest SHA-256 is `f99a51bdbdabf85baa493b91e78d4a8fe8e9925801b10c7c3550bae670f6280f`. Both digests use sorted repository-relative paths and the SHA-256 of each file.

## iPhone 15 Pro delivery

The selected iPhone 15 Pro was paired and reachable. The physical-device build compiled with signing disabled. Both automatic signing attempts timed out at Apple Account sign-in (error `-1001`). Xcode had no development provisioning profile for `local.ki.creator-companion`, so signing, installation and on-device enrollment could not run. The Mac reached the private Tailscale route with system TLS verification. Direct TLS checks to Apple’s sign-in and provisioning endpoints timed out.

A later install retry reached the paired iPhone 15 Pro and failed at the same Xcode account timeout before signing. Xcode’s Apple Accounts sign-in sheet was opened on the Mac for manual sign-in. The retry installed no build.

After the Apple Account sign-in was refreshed, Xcode signed Creator Companion 0.1.0 (1) with a development profile expiring December 5, 2026 UTC. iPhone 15 Pro installation failed at the free-development limit. The device reported Learning, Wishlist and Storylight as its three installed free-development apps. An inventory check confirmed Creator Companion 0.1.0 (1) was already present on the connected iPhone 17 Pro.

The operator approved removing Learning from the iPhone 15 Pro. After removal, the signed Creator Companion installed successfully. The phone’s installed-app inventory confirmed version 0.1.0 (build 1). The first verification launch was denied because the phone was locked.
