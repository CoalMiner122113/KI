# Creator Companion

Creator Companion lets you read active Creator projects and their saved specs on iPhone. Open a spec for rendered Markdown and Mermaid, or switch to **Markdown** to read the source. Send a suggestion or feedback from the project or from the spec you are reading. On the Mac, open the same project in Creator and expand **iPhone feedback** beside the conversation.

## Build and connect

Open `CreatorCompanion.xcodeproj` and select the **CreatorCompanion** scheme. The app targets iOS 17 and uses bundle ID `local.ki.creator-companion`. Select your development team to sign for a physical device. See the [KI device delivery procedure](../../specs/015-ios-app-catalogue/device-delivery.md) for signing and installation.

1. Run the updated KI service on the Mac. The KI installer starts the device listener on loopback port 18769. For a disposable development instance, add `--device-port 18769` to the KI server command when the port is available.
2. In `tailscale serve status`, find the private HTTPS hostname the Mac already uses. Add a path to the existing private Serve configuration. Keep the path in the local target so the KI listener receives the full prefix.

   ```sh
   tailscale serve --bg --set-path=/ki-device/v1/ http://127.0.0.1:18769/ki-device/v1/
   ```

   Check Serve status for the new route and the existing Learning route. On macOS, use the CLI for your installed Tailscale variant. See [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve).
3. On the Mac, open **Creator → iPhone setup**, save the hostname, name the phone, and create a token. Copy the one-time token and the HTTPS address.
4. On the iPhone, connect Tailscale and open **Creator → Set Up Connection**. Enter the HTTPS address and token. The phone saves them in Keychain. Replace or revoke expiring enrollments from Creator’s iPhone setup.

The device API lives at the KI level. Creator is the first scope on it. The existing Learning companion continues using its current route on the same HTTPS hostname. Creator reads live specs and submits feedback while connected. If a send fails, retry from the open composer to reuse the submission ID.

See the [specification and checks](../../specs/024-creator-companion/spec.md).

## Author and approve changes

Choose **Author and approve spec execution** when enrolling this phone from the Mac. Existing review-only enrollments continue to open the library and send feedback. With author access, open **Specs** to create a change, save a draft offline, or edit the latest saved revision. Select the local model or review the OpenAI context before sending a turn. The Mac stores the provider credential.

If the Mac has a newer revision, review both versions before saving. Send **/queue** in Specs chat to review the saved revision, targets and acceptance criteria. Confirm to start execution on the Mac. Open the change to inspect repository, check and delivery receipts. Apply reviewed source and manage publication from the Mac.
