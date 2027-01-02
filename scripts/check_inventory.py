"""Optional browser and native end-to-end Inventory checks. Only synthetic loopback data."""

import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_inventory import InventoryTests, mutation
from ki.server import Queue


def swift(fixture):
    fixture.share()
    origin = f"http://127.0.0.1:{fixture.device.server_port}"
    subprocess.run(["sh", "ios/InventoryCompanion/QA/check.sh"], cwd=ROOT, check=True, env=dict(
        os.environ, INVENTORY_QA_ORIGIN=origin, INVENTORY_QA_TOKEN=fixture.partner))


def browser(fixture):
    from playwright.sync_api import sync_playwright, expect

    fixture.hub.service = fixture.hub.storylight = fixture.hub.comfyui = Mock()
    fixture.hub.service.status.return_value = {"state": "ready"}
    fixture.mac.queue = Queue(fixture.hub.service)
    fixture.hub.inventory_infer = Mock(return_value=json.dumps({
        "answer": "Review the new amount.", "suggestions": [{"row": 1, "field": "quantity", "value": 3}]}))
    with (patch("ki.server.development_apps", return_value=[]), patch("ki.server.models", {}),
          sync_playwright() as pw):
        engine = pw.chromium.launch(executable_path=os.getenv("KI_CHROMIUM"))
        page = engine.new_page(viewport={"width": 1260, "height": 980})
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def button(name):
            page.get_by_role("button", name=name, exact=True).click()

        def capture(label):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), label
            if directory := os.getenv("KI_TEST_IMAGES"):
                page.screenshot(path=Path(directory) / f"{label}.png")

        page.goto(f"http://127.0.0.1:{fixture.mac.server_port}/#services")
        page.locator("#key").fill(fixture.mac.key)
        button("Unlock KI")
        page.get_by_role("link", name="Inventory", exact=True).click()
        page.locator("#first").wait_for()
        capture("empty")
        button("Add first item")
        for label, value in (("Item name", "Brown rice"), ("Location", "Top shelf"), ("Quantity", "0.5"),
                             ("Unit", "kg"), ("Restock below", "1"), ("Notes", "Tea & <coffee>")):
            page.get_by_label(label, exact=True).fill(value)
        capture("edit")
        button("Save item")
        button("Confirm Brown rice")
        expect(page.locator(".last")).to_contain_text("Owner")
        button("Sharing & iPhone")
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#partner").click()
        page.locator("#partner[data-action=enroll]").wait_for()
        fixture.phone(fixture.partner, code=401)
        page.locator("#partner").click()
        page.locator(".token code").wait_for()
        fixture.partner = page.locator(".token code").inner_text()
        assert not fixture.phone(fixture.partner)["inventories"]
        page.get_by_label("Pantry", exact=True).check()
        expect(page.locator("#privacy")).to_contain_text("Shared with partner")
        button("Close")
        expect(page.locator(".token")).to_have_count(0)
        assert [i["id"] for i in fixture.phone(fixture.partner)["inventories"]] == [fixture.pantry]
        button("Ask KI")
        page.locator("#question textarea").fill("Set the rice count to 3 kg.")
        page.locator("#question button.primary").click()
        page.get_by_text("Review the new amount.").wait_for()
        assert fixture.phone(fixture.partner)["inventories"][0]["items"][0]["quantity"] == 0.5
        button("Apply change")
        page.get_by_text("Saved Brown rice").wait_for()
        button("Close")
        assert fixture.phone(fixture.partner)["inventories"][0]["items"][0]["quantity"] == 3
        for name, count, unit, place, days in (("Almond milk", 1, "carton", "Fridge door", 3),
                                                ("Coffee beans", 0, "bags", "Top shelf", None),
                                                ("Lentils", 2, "cans", "Cupboard", 120),
                                                ("Olive oil", 1, "bottle", "Lower shelf", 60)):
            updated = fixture.phone(fixture.partner, mutation(fixture.pantry, item=dict(
                name=name, quantity=count, minimum=1, location=place, unit=unit,
                expires=(date.today() + timedelta(days=days)).isoformat() if days else None)))
            if days and days < 100:
                entry = next(i for i in updated["inventories"][0]["items"] if i["name"] == name)
                fixture.phone(fixture.partner, mutation(fixture.pantry, "confirm", item_id=entry["id"], revision=1))
        button("Refresh")
        expect(page.locator(".identity")).to_have_count(5)
        if os.getenv("KI_TEST_IMAGES"):
            page.mouse.move(0, 0)
            expect(page.locator("#notice")).to_be_empty(timeout=6500)
        capture("pantry")
        page.locator('[data-filter="dates"]').click()
        expect(page.locator(".identity")).to_have_count(1)
        expect(page.locator(".identity")).to_contain_text("Almond milk")
        page.locator('[data-filter="low"]').click()
        expect(page.locator(".identity")).to_have_count(1)
        page.locator('[data-filter="all"]').click()
        page.locator("#search").fill("<coffee>")
        expect(page.locator(".identity")).to_have_count(1)
        button("Brown rice")
        rice = next(i for i in fixture.phone(fixture.partner)["inventories"][0]["items"] if i["name"] == "Brown rice")
        fixture.phone(fixture.partner, mutation(fixture.pantry, "confirm", item_id=rice["id"], revision=rice["revision"]))
        page.get_by_label("Quantity", exact=True).fill("2")
        button("Save changes")
        expect(page.locator("#error")).to_contain_text("This item has changed")
        expect(page.get_by_label("Quantity", exact=True)).to_have_value("2")
        button("Close")
        button("Refresh")
        expect(page.locator(".last")).to_contain_text("Partner")
        button("Brown rice")
        page.get_by_label("Quantity", exact=True).fill("2")
        button("Save changes")
        expect(page.locator("#sheet")).not_to_be_visible()
        with page.expect_download() as download:
            button("Export to Excel")
        assert download.value.suggested_filename == "Pantry.xlsx"
        with ZipFile(download.value.path()) as book:
            assert b"Brown rice" in book.read("xl/worksheets/sheet1.xml")
        button("Coffee beans")
        page.once("dialog", lambda dialog: dialog.accept())
        button("Remove")
        expect(page.locator(".identity")).to_have_count(4)
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            capture(f"phone-{width}")
        button("New inventory")
        page.locator("#newInventory input").fill("Furniture")
        button("Create inventory")
        expect(page.locator("#title")).to_have_text("Furniture")
        expect(page.locator("#privacy")).to_contain_text("Private")
        button("Lock")
        expect(page.locator("#signIn")).to_be_visible()
        assert not errors, errors
        print("Chromium", engine.version, "Mac workflow, sharing, review, Excel and narrow layouts passed.")
        engine.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=["swift", "browser"])
    choice = parser.parse_args().check
    tests = InventoryTests()
    try:
        tests.setUp()
        (swift if choice == "swift" else browser)(tests)
    finally:
        tests.doCleanups()
