"""Optional Chromium checks for 033. Use only the isolated dashboard fixture."""

from pathlib import Path
from urllib.parse import urlsplit

import check_interface as ui


def settled(page):
    page.evaluate("""document.fonts.ready.then(() => new Promise(resolve =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)))))""")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), page.url


def open_page(page, fixture, route, selector):
    # Force a fresh document even if only the fragment changed.
    page.goto("about:blank")
    page.goto(fixture.base + "/#" + route)
    page.locator(selector).first.wait_for()
    settled(page)


def check_link(page, key, step):
    settled(page)
    link = page.locator('#navigation [aria-current="page"]')
    assert link.count() == 1 and link.get_attribute("href") == "#" + key
    bounds = link.evaluate("""a => {
        const menu = a.parentElement, box = menu.getBoundingClientRect(), rect = a.getBoundingClientRect();
        const left = box.left + menu.clientLeft, right = left + menu.clientWidth;
        return {strip:[left,right], link:[rect.left,rect.right], y:scrollY,
            focus:document.activeElement.tagName};
    }""")
    left, right = bounds["strip"]
    x, end = bounds["link"]
    print("UI-13", page.viewport_size["width"], step, key, bounds)
    assert left <= x < end <= right, "Active link outside visible navigation strip"


def navigation(page, fixture):
    for width, height in [(390, 844), (320, 568)]:
        page.set_viewport_size(dict(width=width, height=height))
        page.emulate_media(color_scheme="dark" if width == 320 else "light", reduced_motion="reduce")
        for route, selector in [("tools/sum-values", "#published #fields"), ("evaluations", "#ev-summary"),
                                ("services", ".ki-inspector"), ("models", "#inventory section"),
                                ("overview", ".ki-health")]:
            open_page(page, fixture, route, selector)
            check_link(page, route.split("/")[0], "direct")
        # Change pages without first bringing the destination into view via a click.
        page.evaluate("location.hash = 'services'")
        page.locator(".ki-inspector").wait_for()
        check_link(page, "services", "route")
        page.go_back()
        page.locator(".ki-health").wait_for()
        check_link(page, "overview", "Back")
        page.go_forward()
        page.locator(".ki-inspector").wait_for()
        check_link(page, "services", "Forward")
        menu = page.locator("#navigation")
        menu.evaluate("n => n.scrollLeft = 0")
        page.evaluate("render()")
        settled(page)
        assert menu.evaluate("n => n.scrollLeft") == 0, "Refresh undid manual strip scroll"
        first = menu.locator('[href="#overview"]')
        first.focus()
        page.keyboard.press("Tab")
        assert menu.locator('[href="#specs"]').evaluate("a => a.matches(':focus-visible')")
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Enter")
        page.locator(".ki-health").wait_for()
        check_link(page, "overview", "keyboard")
        assert page.evaluate("document.activeElement.matches('#app h1')")

    page.set_viewport_size(dict(width=1366, height=900))
    open_page(page, fixture, "services", ".ki-inspector")
    check_link(page, "services", "sidebar")
    assert page.locator("#navigation").evaluate("n => !n.scrollLeft && n.scrollWidth === n.clientWidth")
    page.locator("#lock").focus()
    page.evaluate("scrollTo(0, 120)")
    assert page.evaluate("scrollY") == 120
    for width in [390, 320]:
        page.set_viewport_size(dict(width=width, height=844))
        check_link(page, "services", "resize")
        assert page.evaluate("scrollY === 120 && document.activeElement.id === 'lock'")
    print("UI-13 manual scroll, focus, vertical position, history and keyboard passed. Root overflow 0")


def inventory(page, fixture):
    page.set_viewport_size(dict(width=390, height=844))
    profiles = fixture.hub.config("inference_profiles", {})
    response = page.request.get(fixture.base + "/api/v1/state")
    assert response.ok
    state = response.json()
    model = next(m for m in state["models"] if m["id"] == "fixture-local")
    missing = next(m for m in state["models"] if m["id"] == "fixture-missing")
    assert model["available"] and not missing["available"]
    state["models"] = [model, missing]
    missing["installed"] = True
    pattern = fixture.base + "/api/v1/state"

    def snapshot(route):
        if route.request.method != "GET":
            return route.fallback()
        route.fulfill(json=state)

    page.route(pattern, snapshot)
    cards = page.locator("#inventory section")
    local = cards.filter(has_text="fixture-local")
    absent = cards.filter(has_text="fixture-missing")
    for installed, status, current, serving in [
        (False, "stopped", "", "Not serving"),
        (True, "stopped", "fixture-local", "Not serving"),
        (True, "ready", "other", "Not serving"),
        (True, "external", "fixture-local", "Serving status unknown"),
        (True, "ready", "fixture-local", "Serving now"),
    ]:
        model["installed"] = installed
        state["service"].update(state=status, model=current)
        open_page(page, fixture, "models", "#inventory section")
        text = " ".join(local.inner_text().split())
        print("UI-14", installed, status, current, text)
        assert "File present" in text and "Available" not in text
        assert ("Runtime installed" if installed else "Runtime unavailable") in text
        assert serving in text and ("Serving now" in text) == (serving == "Serving now")
        missing_card = absent.inner_text()
        assert "File missing" in missing_card and "Runtime installed" in missing_card
        assert "Serving now" not in absent.inner_text()
        page.locator("#inventory-state").select_option(value="Serving")
        assert cards.count() == int(serving == "Serving now")
        assert page.evaluate("location.hash") == "#models?show=Serving"

    print("UI-14 missing", " ".join(missing_card.split()))
    page.set_viewport_size(dict(width=320, height=568))
    for value, label, ids in [("All", "All models", ["fixture-local", "fixture-missing"]),
                              ("Missing", "File missing", ["fixture-missing"]),
                              ("Serving", "Serving now", ["fixture-local"]),
                              ("Available", "File present", ["fixture-local"])]:
        open_page(page, fixture, "models?q=fixture&show=" + value, "#inventory section")
        assert page.locator("#inventory-state option:checked").inner_text() == label
        assert page.locator("#inventory-query").input_value() == "fixture"
        assert cards.locator("h2").all_inner_texts() == ids
        assert "q=fixture" in page.url and (value == "All" or "show=" + value in page.url)
        print("UI-14 bookmark", value, label, ids)
    page.locator("#inventory-query").fill("fixture local")
    page.wait_for_function("location.hash.includes('q=fixture+local')")
    bookmark = page.evaluate("location.hash")
    assert "show=Available" in bookmark
    local.get_by_text("Evaluations →").click()
    page.locator("#ev-summary").wait_for()
    assert "#evaluations/fixture-local" in page.url
    page.go_back()
    local.wait_for()
    assert page.evaluate("location.hash") == bookmark
    local.get_by_text("Preview in Inference").click()
    page.locator("#if-model").wait_for()
    assert page.locator("#if-model").input_value() == "fixture-local"
    page.go_back()
    local.wait_for()
    assert page.evaluate("location.hash") == bookmark
    page.locator("#inventory-query").fill("")
    page.locator("#inventory-state").select_option(value="Missing")
    absent.get_by_text("Relink file").click()
    page.locator("#artifactId").wait_for()
    assert page.locator("#artifactId").input_value() == "fixture-missing"
    assert fixture.hub.config("inference_profiles", {}) == profiles
    page.unroute(pattern, snapshot)
    print("UI-14 search, Back, evaluation, preview and relink passed. Profiles unchanged")


def overview(page, fixture):
    page.set_viewport_size(dict(width=390, height=844))
    page.emulate_media(color_scheme="light", reduced_motion="reduce")
    response = page.request.get(fixture.base + "/api/v1/state")
    assert response.ok
    state = response.json()
    for key in ("service", "storylight", "opencode", "comfyui"):
        state[key] = {"state": "stopped"}
    for key in ("creator", "learning"):
        state[key] = {"state": "ready"}
    names = ["Alpha & <QA>", "Media", "Index", "Build", "Cache"]
    statuses = ["failed", "conflict", "unhealthy", "unavailable", "failed"]
    pattern = fixture.base + "/api/v1/state"

    def snapshot(route):
        if route.request.method != "GET":
            return route.fallback()
        route.fulfill(json=state)

    page.route(pattern, snapshot)
    hero = page.locator(".ki-health")
    extra = hero.locator("p a")
    for count in [5, 1, 0, 3, 4, 5]:
        if count == 4:
            names[0] = "LongServiceName" * 4
            page.set_viewport_size(dict(width=320, height=568))
            page.emulate_media(color_scheme="dark", reduced_motion="reduce")
        state["managed_services"] = [
            dict(id=f"fixture-{i}", spec={"name": name}, version=1, can_launch=False,
                 state=statuses[i] if i < count else "stopped")
            for i, name in enumerate(names)]
        if not hero.count():
            open_page(page, fixture, "overview", ".ki-health")
        else:
            page.evaluate("render()")
        settled(page)
        expected = "No service alerts" if count == 0 else (
            "1 service needs attention" if count == 1 else f"{count} services need attention")
        assert hero.locator("h2").inner_text() == expected
        assert hero.locator(".ki-gauge strong").inner_text() == "2/11"
        assert hero.locator('.ki-gauge[href="#services?view=running"]').count()
        for url in ("runs", "schedules?view=enabled"):
            assert hero.locator(f'.ki-totals a[href="#{url}"]').count()
        assert page.locator('.grid a[href^="#runs/"]').count()
        assert page.locator('.grid a[href="#schedules"]').count()
        if count:
            visible = hero.locator("p").evaluate("p => p.firstChild.textContent.trim()")
            assert visible == " · ".join(names[:min(count, 3)])
            assert hero.get_by_text("Review services →").get_attribute("href") == "#services?view=attention"
        else:
            assert "Last checked" in hero.locator("p").inner_text()
        assert extra.count() == int(count > 3), "Alert total lacks an exact remainder link"
        if count > 3:
            assert extra.inner_text() == f"+{count-3} more"
            assert extra.get_attribute("href") == "#services?view=attention"
            assert f"all {count} services" in extra.get_attribute("aria-label")
            target = extra
        else:
            target = hero.get_by_text("Review services →" if count else "All services →")
        target.focus()
        page.keyboard.press("Enter")
        page.locator(".ki-views").wait_for()
        if not count:
            page.locator('.ki-views a[href="#services?view=attention"]').click()
        page.locator('.ki-views [aria-current][href="#services?view=attention"]').wait_for()
        settled(page)
        ids = page.locator("li[data-service]").evaluate_all("rows => rows.map(r => r.dataset.service)")
        assert ids == [f"fixture-{i}" for i in range(count)]
        print("UI-15", expected, names[:min(count, 3)], "remainder", max(0, count-3), "filtered", ids)
        page.go_back()
        if not count:
            page.locator(".ki-inspector").wait_for()
            page.go_back()
        hero.wait_for()
        assert target.evaluate("a => a === document.activeElement")
    page.unroute(pattern, snapshot)
    print("UI-15 Enter and Back, live count change, escaped and long names, running and work links passed")


def exercise(page, fixture):
    assert page.request.post(fixture.base + "/api/v1/auth/session",
                             headers={"Authorization": "Bearer " + fixture.server.key}).ok
    blocked = []

    def intercept(route):
        req = route.request
        if (req.method != "GET" or not req.url.startswith(fixture.base + "/")
                or urlsplit(req.url).path.startswith("/api/v1/chat/")):
            blocked.append(req.method)
            return route.abort()
        return route.continue_()

    page.route("**/*", intercept)
    navigation(page, fixture)
    inventory(page, fixture)
    overview(page, fixture)
    assert not blocked, blocked
    print("No browser mutations or external requests after login")


if __name__ == "__main__":
    ui.service.binary = Path("/fixture/bin/llama-server")
    ui.exercise = exercise
    ui.main()
