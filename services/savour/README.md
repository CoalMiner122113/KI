# Savour

Savour is the Mac recipe library in **KI → Services → Savour**. Edit a recipe or a cookbook in the browser. An enrolled [iPhone](../../ios/SavourCompanion/README.md) can read the library offline. An enrolled agent can search the same data while the Mac service is running. Only the Mac editor can change the library.

The browser, recipe types, starter library, artwork and serving calculations come from the Savour Sites demo at `3e72e6e9ee469b814e9b1d515bb137f9b4a755eb`. The new database starts with the 12 starter recipes. The hosted Sites plugin still uses its own database. No sign-in, personal recipe, photo or cloud credential is imported. Choose **Settings → Remove sample recipes** to keep edited entries and clear the untouched samples.

[Approved change](../../specs/changes/036-savour/spec.md) · [API and ownership](../../specs/changes/036-savour/contract.md) · [Local verification](../../specs/changes/036-savour/evidence/2027-01-02.md)

## Build and check the source

Use Node 22.13 or newer with `node:sqlite`, npm and Python 3.11 or newer. From the KI checkout run

```sh
cd services/savour
npm ci
npm run build
npm run typecheck
npm test
cd ../..
python3 -m unittest discover -s tests
python3 -m unittest -v services.savour.tests.acceptance
python3 scripts/check_specs.py --strict specs/changes/036-savour
```

For the full integration test set `SAVOUR_SWIFT_QA=1` for Xcode, `SAVOUR_BROWSER_QA=1` for Playwright with Chromium and `SAVOUR_OPENCODE_QA` to the absolute path of KI’s OpenCode 1.x binary. Run `node services/savour/tests/browser.cjs` for editing, photo uploads, concurrent saves and connection management. The tests start temporary listeners on random loopback ports, never the registered service. The [companion checks](../../ios/SavourCompanion/README.md#build-and-verify) cover the unsigned Xcode builds.

## Register a reviewed release

These steps change this Mac. Use them only when rolling out a reviewed Git revision. Stop an older Savour job in KI first. Keep a private backup of its data directory while stopped. Check that port 18770 is free and no other KI service has that assignment.

1. From `services/savour` run `npm ci` and `python3 install.py`. The installer rebuilds the committed service source. It stages a release, registers a per-user launchd job and writes KI’s registration without loading the job. The plist requests launch on login.
2. From the KI checkout run `python3 ki_ctl.py install` during an approved hub restart. Open **Services → Savour → Start**. Wait for **Running** and choose **Open Savour**. Each launch ticket expires in 45 seconds and is usable once. The browser session lasts eight hours.
3. Check that you can open a starter recipe, adjust servings and reopen the library. The operator interface, photos, device API and MCP require no model. **Stop** and **Restart** target the verified Savour job. If the port is occupied or the registration differs from the login agent, inspect the conflict before retrying.

The Mac stores `savour.sqlite`, `operator.key`, `service.log` and `releases/<commit>/` under `~/Library/Application Support/Savour/`. KI stores the active registration and release history in `~/Library/Application Support/KI/savour-service.json`. The supervisor is `~/Library/LaunchAgents/local.ki.savour.plist`. Keep these private. Each newly registered commit receives a new catalogue version. To return to a prior version, stop Savour and repeat registration from that reviewed revision, then reload KI. Check database compatibility before rollback. Preserve the data directory and registration so the library ID, enrollments and existing pins survive.

## Connect the phone

On an approved private network, use [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) for the device prefix only. Check existing paths before and after adding this one. Keep KI administration, the Savour editor and MCP on loopback.

```sh
tailscale serve status
tailscale serve --bg --set-path=/savour-device/v1/ http://127.0.0.1:18770/savour-device/v1/
tailscale serve status
```

In **Savour → iPhone & MCP → iPhone** save the full Mac hostname ending in `.ts.net`. Name the phone and create a token. Enter the displayed HTTPS address and token in Savour Companion. The [phone guide](../../ios/SavourCompanion/README.md) covers signing, refresh, offline storage and forgetting a library. Revoke access from the Mac. A revoked phone keeps what it already downloaded.

## Connect KI’s agent

Open **iPhone & MCP → MCP**. Name the client, create a token and copy it once. Give each agent a different token. A client with HTTP support can send it as a Bearer credential to `http://127.0.0.1:18770/mcp`.

For KI’s OpenCode 1.x, run this in `services/savour` and paste the token at the hidden prompt.

```sh
python3 mcp_stdio.py --setup --token-file "$HOME/.config/savour/ki.key"
```

The helper verifies discovery, creates an owner-only file and prints a configuration containing the file path. Merge that `mcp.savour` entry into the desired project’s local `opencode.json`. Preserve provider settings. Reopen the project in KI’s OpenCode session and check `mcp list` with the same binary. For [OpenCode 2](https://opencode.ai/docs/mcp-servers/), place the entry under `mcp.servers.savour` and omit `enabled`. Keep the token out of chat, Git, logs and command arguments.

Try “Find recipes with lemon and rice, then show the ingredients for three servings.” The four available tools are `list_recipes`, `get_recipe`, `list_cookbooks` and `get_serving_defaults`. They return text data. Serving adjustments leave the original quantities intact. Enrollments expire in 90 days. For renewal, create a fresh token and file, update the client and revoke the old enrollment.

## Optional personal ChatGPT connection

ChatGPT cannot reach Mac loopback directly. Use a [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) only if the intended account or workspace supports it. The stdio bridge acts as one Savour reader for everyone allowed to invoke the tunnel. Only use it in a private, single-user context. Anyone granted access could read the recipe library, including notes. Recipe results used in a chat leave the Mac.

1. Issue a separate MCP enrollment. From `services/savour` run `python3 mcp_stdio.py --setup --token-file "$HOME/.config/savour/chatgpt.key"`. Leave the KI token separate.
2. Follow OpenAI’s tunnel guide to associate the personal workspace, install `tunnel-client` and supply its restricted runtime credential privately. The tunnel credential and Savour token serve different purposes.
3. For this Mac’s checkout path, with `TUNNEL_ID` set to the selected tunnel identifier, use the local stdio profile below. The bridge handles Savour authentication on the Mac.

```sh
tunnel-client init --sample sample_mcp_stdio_local --profile savour --tunnel-id "$TUNNEL_ID" \
  --mcp-command "python3 $HOME/Developer/KI/platform/ki/services/savour/mcp_stdio.py --token-file $HOME/.config/savour/chatgpt.key"
tunnel-client doctor --profile savour --explain
tunnel-client run --profile savour
```

4. With the client running, use [Add custom MCP server](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) in ChatGPT and select **Tunnel**. Choose this private tunnel. The stdio transport takes no additional user credentials. Verify that only the four read tools appear. Test with a starter recipe. Stop the tunnel and revoke the enrollment to disconnect. Do not share the tunnel or publish this bridge as a multi-user plugin.
