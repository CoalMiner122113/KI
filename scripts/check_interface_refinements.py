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
    assert not blocked, blocked
    print("No browser mutations or external requests after login")


if __name__ == "__main__":
    ui.service.binary = Path("/fixture/bin/llama-server")
    ui.exercise = exercise
    ui.main()
