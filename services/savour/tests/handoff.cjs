// Called by acceptance.py on temporary loopback listeners.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require("playwright");

async function check() {
  const origin = "http://127.0.0.1:" + process.argv[2];
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(8000);
    const response = await page.request.post(origin + "/api/v1/auth/session", {
      headers: { Authorization: "Bearer " + fs.readFileSync(0, "utf8") },
    });
    assert.ok(response.ok());
    await page.goto(origin + "/#services");
    await page.getByRole("link", { name: "Savour", exact: true }).click();
    if (process.argv[3] === "setup") {
      await page.getByRole("heading", { name: "Set up Savour" }).waitFor();
      assert.equal(await page.getByRole("button", { name: "Open Savour" }).count(), 0);
      return;
    }
    await page.getByRole("button", { name: "Open Savour" }).click();
    await page.getByRole("button", { name: "Lemon Herb Chicken & Rice", exact: true }).click();
    assert.equal(await page.getByRole("dialog").count(), 1);
    assert.ok(!page.url().includes("#"));
  } finally {
    await browser.close();
  }
}

check().catch((error) => {
  console.error(error.message.replace(/#key=\S+|[\w-]{43,}/g, "[redacted]"));
  process.exitCode = 1;
});
