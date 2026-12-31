"""Optional Chromium acceptance checks. Use a disposable HOME and synthetic dashboard fixtures."""

import json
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
from test_learning import LearningTests, synthetic_model
from ki.learning import Learning
from ki import creator, creator_repo, evaluations, service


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
        # During resize Chromium can retain the previous scroll bounds for several frames.
        page.evaluate("document.fonts.ready.then(() => true)")
        page.wait_for_function("innerWidth === 390 && document.documentElement.scrollWidth <= innerWidth",
                               timeout=2000)
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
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
    review = page.get_by_text("Review services →")
    review.focus()
    review.press("Enter")
    page.locator(".ki-inspector").wait_for()
    assert not page.locator('[data-service="beta"]').count()
    page.get_by_label("Inspect Alpha", exact=True).click()
    page.locator('.ki-inspector h2', has_text="Alpha").wait_for()
    assert "timed out" in page.locator(".ki-inspector").inner_text()
    page.get_by_text("View details →").press("Enter")
    page.get_by_text("Managed service", exact=True).wait_for()
    page.go_back()
    page.locator('.ki-inspector h2', has_text="Alpha").wait_for()
    assert page.get_by_text("View details →").evaluate("a => a === document.activeElement")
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
    page.locator("#toolSpecPermissions").fill('["model:infer"]')
    button("Checks")
    page.locator("#sample").wait_for()
    assert "Grant model:infer" in page.locator("#grant-diff").inner_text()
    assert "model:infer" not in fixture.hub.definition("sum-values", 0)["spec"]["permissions"]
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
    submitted = fixture.hub.rows("SELECT v,input FROM runs WHERE state='queued'")
    assert len(submitted) == 1 and submitted[0]["v"] == 1
    assert json.loads(submitted[0]["input"]) == {"values": [8, 7]}
    print("UI-05 published input, draft isolation, version pin, three dates, pause and run filters passed")

    visit("creator/#/projects", ".project-card")
    page.get_by_text("Fixture project", exact=True).click()
    page.get_by_text("Saved outline", exact=True).wait_for()
    button("Conversation")
    assert not page.locator(".conversation").is_visible()
    button("Conversation")
    page.get_by_role("link", name="Project versions", exact=True).click()
    page.locator(".reader h1", has_text="Project versions").wait_for()
    assert not page.locator(".stages").count()
    page.get_by_text("Project specs →").click()
    page.locator(".sx-pane").get_by_text("Project files", exact=True).click()
    page.locator(".sx-pane").get_by_text("Project spec", exact=True).click()
    page.locator(".sx-pane").get_by_role("link", name="Baseline", exact=True).click()
    page.get_by_text("Draft from this spec", exact=True).wait_for()
    page.get_by_text("Ask KI", exact=True).click()
    page.frame_locator(".sx-chat iframe").get_by_text("Source spec", exact=True).wait_for()
    assert page.locator(".sx-pane").get_by_text("Saved outline").is_visible()
    capture("specs")
    page.get_by_label("Close chat").click()
    page.get_by_text("Draft from this spec", exact=True).click()
    assert page.locator("#spec-owner").input_value() == fixture.project
    page.locator("#spec-write-title").fill("Draft example")
    page.locator("#spec-write-body").fill("First version")
    page.get_by_role("link", name="Overview", exact=True).click()
    page.locator(".ki-health").wait_for()
    page.go_back()
    page.get_by_text("Restored unsaved changes").wait_for()
    button("Preview")
    assert page.locator("#spec-write-preview").inner_text() == "First version"
    button("Save revision")
    page.get_by_text("Edit spec", exact=True).click()
    page.locator("#spec-write-body").fill("Revised version")
    button("Save revision")
    page.get_by_text("Compare revisions", exact=True).click()
    button("Compare")
    page.locator("#comparison-text", has_text="Revised version").wait_for()
    assert "First version" in page.locator("#comparison-text").inner_text()
    narrow()
    visit("creator/#/catalog", ".artifact-link")
    page.locator(".artifact-link", has_text="sum-values").click()
    page.get_by_text("Published spec and contracts", exact=True).click()
    visit("creator/#/catalog/ios-app", ".artifact-link")
    page.locator(".artifact-link", has_text="Storylight Companion").click()
    button("QA and release")
    assert page.locator("#ios-3").is_visible()
    print("UI-06 project, chat source, Markdown revision comparison, tool and iOS catalog passed")
    visit("#overview", ".ki-health")

    visit("#models", "#inventory section")
    page.locator("#inventory-query").fill("missing")
    assert page.locator("#inventory section").count() == 1
    page.get_by_text("Relink file", exact=True).click()
    page.locator("#artifactId").wait_for()
    assert page.locator("#artifactId").input_value() == "fixture-missing"
    page.locator("#inventory-state").select_option(value="Available")
    assert page.locator("#inventory-state option:checked").inner_text() == "File present"
    page.get_by_text("Preview in Inference", exact=True).click()
    page.locator("#if-model").wait_for()
    assert page.locator("#if-model").input_value() == "fixture-local"
    assert fixture.hub.config("inference_profiles", {}) == {}
    page.locator("#if-runtime").select_option("custom")
    assert page.locator("#if-models").count() == 1
    assert page.locator("#if-model").input_value() == ""
    page.locator("#if-runtime").select_option("ki")
    assert page.locator("#if-model").input_value() == "fixture-local"
    assert fixture.hub.config("inference_profiles", {}) == {}
    page.locator("#if-evals").click()
    page.locator("#ev-summary").wait_for()
    assert "fixture local" in page.locator("#ev-summary").inner_text().lower()
    page.locator("#ev-context").select_option(index=1)
    context = page.locator("#ev-context").input_value()
    button("Plan trials")
    page.locator("#ev-plan").wait_for()
    assert not page.locator("#ev-consent").is_checked()
    assert page.locator("#ev-queue").is_disabled()
    button("History")
    page.locator("#ev-history").wait_for()
    assert not page.locator("#ev-plan").is_visible()
    button("Compare")
    assert page.locator("#ev-context").input_value() == context
    assert fixture.server.evaluations.view()["runs"] == []
    capture("evaluations")
    narrow()
    narrow()
    visit("creator/#/models", ".assignment")
    page.locator("#assignment-filter").fill("fixture local llama")
    assert page.locator("#creator-model-task option[value=fixture-missing]").get_attribute("hidden") is not None
    page.locator("#creator-model-task").select_option(value="fixture-local")
    assert "Task planning" in page.locator("#assignment-status").inner_text()
    button("Discard changes")
    page.get_by_text("No pending changes").wait_for()
    assert fixture.hub.config("creator_model_assignments", {}) == {}
    narrow()
    print("UI-07 inventory, unsaved preview, trial tabs, consent and assignment discard passed")
    visit("#overview", ".ki-health")

    visit("#services/opencode", ".oc-welcome")
    assert "not installed" in page.locator(".oc-welcome").inner_text()
    assert not page.locator('[data-act="oc/start"],[data-act="oc/stop"]').count()
    button("Recheck")
    narrow()
    capture("opencode")

    # Exercise the connected UI without starting an agent or contacting a model.
    def chat(route):
        body = {
            "status": {"opencode": {"state": "ready"}, "model": "fixture-local"},
            "project": {"project": "/fixture/example", "sessions": [{"title": "Inspection", "id": "test"}],
                        "skills": [], "creator_context": {"project_id": fixture.project,
                        "project": "Example", "revision": "synthetic-rev"}},
            "session": {"messages": [], "questions": [], "session": {"title": "Inspection"},
                        "status": {"type": "idle"}, "permissions": [
                            {"permission": "edit", "patterns": ["example.txt"], "id": "request"}]},
            "diff": [], "events": {}
        }
        route.fulfill(json=body[route.request.url.split("?")[0].split("/")[-1]])

    page.route("**/api/v1/chat/**", chat)
    page.evaluate("sessionStorage.kiOpenCodeProject = '/fixture/example'")
    page.reload()
    visit("#services/opencode/test", "#ocRequests .oc-request")
    assert "example.txt" in page.locator("#ocRequests").inner_text()
    assert page.locator("#ocRequests button").all_inner_texts() == ["Deny"]
    page.locator("#ocPrompt").fill("Synthetic draft")
    ask = page.locator("#ocAsk").get_attribute("href")
    assert fixture.project in ask and "synthetic-rev" in ask and "example" not in ask
    page.locator("#ocAsk").click()
    page.locator(".sx-chat").wait_for()
    page.go_back()
    page.locator("#ocPrompt").wait_for()
    assert page.locator("#ocPrompt").input_value() == "Synthetic draft"
    narrow()
    visit("learning/", "#view h1")
    page.unroute("**/api/v1/chat/**")
    page.get_by_text("What do you want to learn?").wait_for()
    button("Review queue")
    page.get_by_text("No flashcards are due.").wait_for()
    course = LearningTests()
    course.learning = fixture.server.learning
    identifier = course.intake()
    course.drain()
    assert "cards" not in course.learning.courses(True)[0]["modules"][0]
    button("Back to courses")
    button("Open course")
    page.get_by_role("button", name="Study module").first.click()
    page.get_by_text("Prompt processing", exact=True).wait_for()
    page.get_by_text("Progress synced").wait_for()
    page.route("**/api/v1/learning/sync", lambda route: route.abort())
    button("History")
    page.get_by_text("No quiz attempts yet.").wait_for()
    page.get_by_text("1 saved locally · Sync interrupted").wait_for()
    button("Courses")
    page.get_by_text("Last step · History · Revision 1").wait_for()
    capture("learning")
    narrow()
    page.unroute("**/api/v1/learning/sync")
    button("Continue studying")
    page.get_by_text("Progress synced").wait_for()
    page.get_by_text("No quiz attempts yet.").wait_for()
    course.learning.study("POST", "sync", {"after": 0, "events": [
        dict(course=identifier, module=0, revision=1, id=secrets.token_hex(16),
             time=1700000000000, kind="issue", item="lesson", value="Clarify this lesson.")]})
    course.drain()
    button("Courses")
    page.get_by_text("Corrected revision 2", exact=False).first.wait_for()
    button("Open corrected revision")
    page.get_by_text("Revision 2", exact=True).wait_for()
    button("iPhone setup")
    page.get_by_text("KI Learning on iPhone").wait_for()
    assert "/learning-device/v1/" in page.locator(".ki-pair").inner_text()
    assert not page.locator("dialog").count()
    assert not fixture.hub.rows("SELECT id FROM learning_devices")
    narrow()
    visit("creator/#/companion", "#companion-host")
    assert "Start KI with its device listener" in page.locator(".ki-pair").inner_text()
    assert not page.locator("#companion-label,.device-token").count()
    capture("pairing")
    narrow()
    print("UI-08 agent readiness, scoped draft, pending sync, correction and pairing boundaries passed")
    visit("#overview", ".ki-health")

    page.route("**/api/v1/auth/lock", lambda route: route.fulfill(status=503), times=1)
    button("Lock KI in this browser")
    page.get_by_text("Unable to lock this browser. Try again.").wait_for()
    assert page.locator(".ki-health").is_visible()
    button("Lock KI in this browser")
    page.locator("#kiUnlock").wait_for()
    assert not page.locator("#lock").is_visible()
    page.reload()
    page.locator("#kiUnlock").wait_for()
    print("Lock failure, explicit retry and session invalidation passed")


def main():
    fixture = DashboardTests()
    with (tempfile.TemporaryDirectory() as home, patch.dict(os.environ, HOME=home),
          patch("ki.service_builder._listener", side_effect=listener),
          patch("ki.service_builder._health", return_value=True),
          patch("ki.service_builder._can_launch", return_value=True),
          patch.object(service, "root", Path(home)), patch.dict(service.models, clear=True),
          patch("ki.service.output", side_effect=PermissionError("fixture")),
          patch("ki.service_storylight.output", side_effect=PermissionError("fixture")),
          sync_playwright() as pw):
        try:
            fixture.setUp()
            fixture.server.key = secrets.token_urlsafe(32)
            project = creator.load(fixture.hub, fixture.project)
            project["repo"] = creator_repo.location(fixture.hub, project["title"], fixture.project)
            creator_repo.provision(project["repo"], fixture.project)
            creator.store(fixture.hub, project)
            process = Mock(pid=72)
            process.poll.return_value = None
            fixture.hub.managed_service_processes["beta"] = process
            fixture.hub.learning_service = None
            fixture.server.learning = Learning(fixture.hub, synthetic_model)
            artifact = Path(home) / "fixture.gguf"
            artifact.write_bytes(b"GGUF")
            service.models.update({"fixture-local": artifact, "fixture-missing": Path(home) / "absent.gguf"})
            fixture.server.evaluations = evaluations.Pipeline(fixture.server)
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page(viewport={"width": 1212, "height": 799})
            page.emulate_media(reduced_motion="reduce")
            page.set_default_timeout(12000)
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
