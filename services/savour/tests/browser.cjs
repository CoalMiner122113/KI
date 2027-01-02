// Build Savour first. Playwright and its Chromium browser are test-host dependencies.
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { randomBytes, createHmac } = require("node:crypto");
const { once } = require("node:events");
const fs = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { chromium } = require("playwright");

const root = join(__dirname, "..");
const button = (view, name) => view.getByRole("button", { name, exact: true });
const dialog = (view, name) => view.getByRole("dialog", { name, exact: true });

async function recipes(page) {
  await button(page, "Lemon Herb Chicken & Rice").waitFor();
  assert.equal(await page.getByRole("article").count(), 12);
  if (process.env.SAVOUR_PREVIEW) {
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].filter(img => img.getBoundingClientRect().top < innerHeight)
        .map(img => img.decode()));
    });
    await page.screenshot({ path: process.env.SAVOUR_PREVIEW });
  }
  await button(page, "New cookbook").click();
  await page.getByLabel("Cookbook name").fill("Market bag");
  await button(page, "Create cookbook").click();
  await page.getByRole("heading", { name: "Market bag" }).waitFor();

  await button(page, "Add recipe").click();
  const editor = dialog(page, "Add recipe");
  await editor.getByLabel("Recipe name").fill("Café salad");
  await editor.getByLabel("Favorite").check();
  await editor.getByLabel("Cook time (min)").fill("15");
  await editor.getByLabel("Original servings").fill("2");
  await editor.getByLabel("Quantity 1").fill("1 1/2");
  await editor.getByLabel("Unit 1").fill("cups");
  await editor.getByLabel("Ingredient 1", { exact: true }).fill("radicchio");
  await editor.getByLabel("Step 1", { exact: true }).fill("Toss the leaves.");
  await editor.locator('input[type="file"]').setInputFiles(join(root, "public/recipes/salad.webp"));
  await button(editor, "Replace photo").waitFor();
  await button(editor, "Save recipe").click();
  const detail = dialog(page, "Café salad");
  await detail.getByLabel("Servings", { exact: true }).fill("4");
  await detail.getByText("3 cups", { exact: true }).waitFor();
  await button(detail, "Edit recipe").click();
  const edit = dialog(page, "Edit recipe");
  assert.equal(await edit.getByLabel("Quantity 1").inputValue(), "1½");
  await edit.getByLabel("Recipe name").fill("Café slaw");
  await button(edit, "Save recipe").click();
  await dialog(page, "Café slaw").waitFor();

  await page.reload();
  await page.getByRole("searchbox").fill("cafe radicchio market");
  await button(page, "Café slaw").click();
  const saved = dialog(page, "Café slaw");
  await saved.getByText("Toss the leaves.").waitFor();
  await button(saved, "Remove from favorites, Café slaw").waitFor();
  await button(saved, "Market bag").waitFor();
  await saved.locator('img[src^="/api/photos/"]').evaluate((img) => img.decode());
  await button(saved, "Close").click();
  assert.equal(await page.getByRole("article").count(), 1);
}

async function staleSave(page, origin) {
  await button(page, "Café slaw").click();
  await button(dialog(page, "Café slaw"), "Edit recipe").click();
  const stale = dialog(page, "Edit recipe");
  await stale.getByLabel("Notes").fill("Second batch");
  const other = await page.context().newPage();
  await other.goto(origin);
  await button(other, "Café slaw").click();
  await button(dialog(other, "Café slaw"), "Edit recipe").click();
  const edit = dialog(other, "Edit recipe");
  await edit.getByLabel("Notes").fill("Freshly chopped");
  await button(edit, "Save recipe").click();
  await dialog(other, "Café slaw").getByText("Freshly chopped").waitFor();
  await other.close();

  const rejected = page.waitForResponse((r) =>
    r.url() === origin + "/api/library" && r.request().method() === "POST");
  await button(stale, "Save recipe").click();
  assert.equal((await rejected).status(), 409);
  await stale.getByText(/library changed elsewhere/).waitFor();
  assert.equal(await stale.getByLabel("Notes").inputValue(), "Second batch");
  await page.reload();
  await button(page, "Café slaw").click();
  const saved = dialog(page, "Café slaw");
  await saved.getByText("Freshly chopped").waitFor();
  await button(saved, "Close").click();
}

async function connections(page, origin) {
  await button(page, "iPhone & MCP").click();
  const setup = dialog(page, "iPhone & MCP");
  const label = setup.getByLabel("Connection name");
  const create = button(setup, "Create token");
  await label.fill("Kitchen phone");
  assert.ok(await create.isDisabled());
  await setup.getByLabel("Mac hostname").fill("kitchen.example.ts.net");
  await button(setup, "Save host").click();
  assert.equal(await setup.getByLabel("iPhone address", { exact: true }).inputValue(), "https://kitchen.example.ts.net");

  for (const phone of [true, false]) {
    if (!phone) {
      await button(setup, "MCP").click();
      assert.equal(await setup.getByLabel("MCP endpoint", { exact: true }).inputValue(), origin + "/mcp");
      await label.fill("Kitchen agent");
    }
    await create.click();
    const field = setup.getByLabel("Access token", { exact: true });
    assert.ok(/^•+$/.test(await field.inputValue()));
    await button(setup, "Show token").click();
    const token = await field.inputValue();
    assert.ok(/^[\w-]{43}$/.test(token));
    const check = async () => {
      const response = await fetch(origin + (phone ? "/savour-device/v1/library" : "/mcp"), {
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
        method: phone ? "GET" : "POST",
        body: phone ? undefined : JSON.stringify({ jsonrpc: "2.0", method: "tools/list", id: 1 }),
      });
      await response.arrayBuffer();
      return response.status;
    };
    assert.equal(await check(), 200);
    await button(setup, "Done").click();
    assert.equal(await field.count(), 0);
    await button(setup, "Revoke").click();
    await button(dialog(page, "Revoke access?"), "Revoke").click();
    await setup.getByText((phone ? "iPhone" : "MCP") + " · Revoked").waitFor();
    assert.equal(await check(), 401);
  }
  await button(setup, "Close").click();
}

async function main() {
  const home = fs.mkdtempSync(join(tmpdir(), "savour-ui-"));
  const key = randomBytes(32).toString("base64url");
  fs.writeFileSync(join(home, "operator.key"), key, { mode: 0o600 });
  const child = spawn(process.execPath, [join(root, "dist/server.mjs"), "--home", home, "--port", "0"],
    { stdio: ["ignore", "pipe", "inherit"] });
  const stopped = once(child, "exit");
  let browser;
  try {
    const [ready] = await Promise.race([
      once(child.stdout, "data"),
      stopped.then(() => { throw new Error("Savour stopped before startup"); }),
    ]);
    const port = ready.toString().match(/^Savour ready on 127\.0\.0\.1:(\d+)/)[1];
    const origin = "http://127.0.0.1:" + port;
    browser = await chromium.launch();
    const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
    context.setDefaultTimeout(5000);
    let errors = 0;
    context.on("page", (tab) => tab.on("pageerror", () => { errors++; }));
    const page = await context.newPage();
    const launch = Math.floor(Date.now() / 1000 + 45) + "." + randomBytes(16).toString("hex");
    const signature = createHmac("sha256", key).update("savour-launch:" + launch).digest("hex");
    const session = page.waitForRequest(origin + "/api/session");
    await page.goto(origin + "/#key=" + launch + "." + signature);
    assert.ok(page.url() === origin + "/");
    // Same-origin referrers keep WebKit's POST Origin valid. No launch ticket leaves the page URL.
    assert.equal(await (await session).headerValue("referer"), origin + "/");
    await recipes(page);
    console.log("PASS starter library, cookbook, create, photo, favorite, portions, edit, reload and search");
    await staleSave(page, origin);
    console.log("PASS stale save rejected, draft retained and newer recipe preserved");
    await connections(page, origin);
    console.log("PASS phone host, phone and MCP enrollment, masking, authenticated reads and revocation");
    await page.context().clearCookies();
    await page.reload();
    await page.getByText(/Open Savour again from KI/).waitFor();
    assert.equal(errors, 0);
    console.log("PASS expired session and zero uncaught browser errors");
  } finally {
    await browser?.close();
    child.kill();
    await stopped;
    fs.rmSync(home, { recursive: true, force: true });
  }
}

main().catch((error) => {
  // Playwright navigation errors may otherwise include a launch ticket.
  console.error(error.message.replace(/#key=\S+|[\w-]{43,}/g, "[redacted]"));
  process.exitCode = 1;
});
