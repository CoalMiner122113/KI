"""Optional Chromium acceptance checks. Use a disposable HOME and synthetic dashboard fixtures."""

import os
import shutil
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_portable_dashboard import DashboardTests
from ki.learning import Learning


def listener(port):
    if port == 19081:
        raise subprocess.TimeoutExpired("fixture", 4)
    return dict(pid=72, owner="fixture", address=f"127.0.0.1:{port}")


def exercise(page, fixture):
    def capture(name):
        if directory := os.environ.get("KI_TEST_IMAGES"):
            page.screenshot(path=Path(directory) / (name + ".png"))

    def visit(route, selector):
        page.goto(fixture.base + "/" + route)
        page.locator(selector).first.wait_for()

    def narrow():
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url
        page.set_viewport_size({"width": 1212, "height": 799})

    def button(title):
        page.get_by_role("button", name=title, exact=True).click()

    visit("#overview", "#kiUnlock")
    page.locator("#key").fill(fixture.server.key)
    button("Unlock KI")
    page.locator(".ki-health").wait_for()
    capture("overview")
    for heading in ("Recent runs", "Upcoming tasks"):
        assert page.get_by_role("heading", name=heading).bounding_box()["y"] < 700
    assert page.locator('[data-service="alpha"] button').count() == 0
    assert page.locator('[data-service="beta"] button').inner_text() == "Stop"
    narrow()
    page.get_by_text("Review services →").click()
    page.locator(".ki-inspector").wait_for()
    assert not page.locator('[data-service="beta"]').count()
    page.get_by_label("Inspect Alpha", exact=True).click()
    page.locator('.ki-inspector h2', has_text="Alpha").wait_for()
    assert "timed out" in page.locator(".ki-inspector").inner_text()
    page.get_by_text("View details →").click()
    page.get_by_text("Managed service", exact=True).wait_for()
    page.go_back()
    page.locator('.ki-inspector h2', has_text="Alpha").wait_for()
    narrow()
    visit("#apps", ".ki-device")
    page.locator("summary").first.click()
    page.get_by_text("Application status →").first.click()
    page.get_by_text("Application status", exact=True).wait_for()
    visit("#about/update", ".manual-content")
    assert "Draft from this spec" in page.locator(".manual-content").inner_text()
    page.get_by_label("Appearance").select_option("dark")
    print("UI-04 overview, controls, filtered diagnostics, back, apps, help and narrow layout passed")

    visit("#tools", 'a[href="#tools/sum-values"]')
    page.get_by_text("sum-values", exact=True).click()
    page.locator("#published #fields").wait_for()
    narrow()
    capture("tool")
    page.locator("[data-field=values]").fill("[8, 7]")
    button("Edit JSON")
    assert "8" in page.locator("#args").input_value()
    button("Edit fields")
    button("Draft")
    page.locator("#toolId").wait_for()
    assert page.locator("#sample").input_value() != page.locator("#args").input_value()
    button("Checks")
    page.locator("#sample").wait_for()
    button("Workflow")
    page.locator("#wfCanvas").wait_for()
    button("Versions")
    page.get_by_text("View version 1").wait_for()
    button("Run")
    page.get_by_text("Schedule this version →").click()
    page.locator("#occurrences .row").first.wait_for()
    assert page.locator("#target").input_value() == "sum-values/1"
    assert page.locator("#occurrences .row").count() == 3
    page.locator("#enabled").uncheck()
    button("Preview next run")
    page.locator("#occurrences", has_text="If resumed").wait_for()
    capture("schedule")
    narrow()
    visit("#schedules", 'a[href^="#schedules/"]')
    page.get_by_text("sum-values", exact=True).click()
    page.locator("#occurrences", has_text="If resumed").wait_for()
    visit("#runs", "#history")
    page.locator("#filter").select_option(label="completed")
    page.locator("#tool").select_option(label="sum-values")
    page.locator("#history a").first.click()
    page.get_by_text("Run details", exact=True).wait_for()
    assert page.get_by_text("5", exact=True).is_visible()
    page.go_back()
    page.locator("#history").wait_for()
    assert page.locator("#filter").input_value() == "completed"
    assert page.locator("#tool").input_value() == "sum-values"
    assert len(fixture.hub.rows("SELECT id FROM runs")) == 1
    assert len(fixture.hub.rows("SELECT id FROM schedules")) == 1
    visit("#tools/sum-values", "#fields")
    page.locator("[data-field=values]").fill("[8, 7]")
    button("Run tool")
    page.get_by_text("Run details", exact=True).wait_for()
    # The fixture has no execution worker. Verify dispatch without running a process.
    import json
    submitted = fixture.hub.rows("SELECT v,input FROM runs WHERE state='queued'")
    assert len(submitted) == 1 and submitted[0]["v"] == 1
    assert json.loads(submitted[0]["input"]) == {"values": [8, 7]}
    print("UI-05 published input, draft isolation, version pin, three dates, pause and run filters passed")

    button("Lock KI in this browser")
    page.locator("#kiUnlock").wait_for()
    assert not page.locator("#lock").is_visible()


def main():
    fixture = DashboardTests()
    with (tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home),
          patch("ki.service_builder._listener", side_effect=listener),
          patch("ki.service_builder._health", return_value=True),
          patch("ki.service_builder._can_launch", return_value=True),
          patch("ki.service.output", side_effect=PermissionError("fixture")),
          patch("ki.service_storylight.output", side_effect=PermissionError("fixture")),
          sync_playwright() as pw):
        try:
            fixture.setUp()
            fixture.server.key = secrets.token_urlsafe(32)
            process = Mock(pid=72)
            process.poll.return_value = None
            fixture.hub.managed_service_processes["beta"] = process
            fixture.hub.learning_service = None
            fixture.server.learning = Learning(fixture.hub)
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page(viewport={"width": 1212, "height": 799})
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            exercise(page, fixture)
            assert not errors, errors
            process.terminate.assert_not_called()
            print("Chromium", browser.version, "passed")
            browser.close()
        finally:
            fixture.doCleanups()


if __name__ == "__main__":
    main()
