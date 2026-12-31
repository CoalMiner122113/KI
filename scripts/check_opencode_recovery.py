"""OpenCode browser regressions. Run separately with Playwright and synthetic KI data."""

import os
from pathlib import Path
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

import check_interface as ui


# The browser drives the real KI UI. Only the OpenCode transport is simulated.
# Neither events nor unexpected requests may fall through to a running agent.
TRANSPORT = """
projectId => {
    const original = window.fetch;
    const lab = window.lab = {
        reads: [], posts: [], pending: {}, errors: [], active: 0, peak: 0, next: 'idle',
        snapshot(session, kind) {
            const pending = kind === 'busy' || kind === 'question';
            return {
                session: {id: session, title: 'Session ' + session},
                messages: [{info: {role:'assistant'}, parts:[{type:'text', text:'Transcript ' + session}]}],
                status: {type: pending ? 'busy' : 'idle'}, tasks: [],
                permissions: kind === 'busy' ? [{id:'per1', permission:'edit', patterns:['sample.txt']}] : [],
                questions: pending ? [{id:'que1', questions:[{question:'Choose', options:[{label:'Alpha'}]}]}] : []
            };
        }
    };
    window.fetch = async (input, options = {}) => {
        const url = new URL(input, location.href);
        if (!url.pathname.startsWith('/api/v1/chat/')) return original(input, options);
        const name = url.pathname.split('/').pop();
        const session = url.searchParams.get('session');
        if (options.method && options.method !== 'GET') {
            const body = JSON.parse(options.body);
            const action = name === 'question' && body.reject ? 'dismiss' : name;
            lab.posts.push({action, body});
            if (options.method !== 'POST' || action !== lab.allow) {
                lab.errors.push(action);
                return Response.json({}, {status:405});
            }
            lab.allow = null;
            return new Promise((resolve, reject) => {
                lab.pending[action] = result => {
                    delete lab.pending[action];
                    if (result === 'lost') reject(new TypeError('Lost reply'));
                    else resolve(Response.json(result === 200 ? {accepted:true} : {error:'Declined'}, {status:result}));
                };
            });
        }
        // A separate Playwright route handles the real-clock transport check.
        if (name === 'session' && session === 'clock') return original(input, options);
        if (name === 'status') return Response.json({opencode:{state:'ready'}, model:'fixture-local'});
        if (name === 'project') return Response.json({
            project:url.searchParams.get('project'), skills:[],
            sessions:['A','B','clock'].map(id => ({id,title:'Session '+id})),
            creator_context:{project_id:url.searchParams.get('creator_project') || projectId,
                project:'Fixture', revision:url.searchParams.get('creator_revision') || 'synthetic-rev'}
        });
        if (name === 'diff') return Response.json([]);
        if (name === 'events') {
            const stream = new ReadableStream({
                start(controller) {
                    lab.burst = () => {
                        for (let i=0; i<20; i++) controller.enqueue(new TextEncoder().encode('data: refresh\\n\\n'));
                    };
                    lab.drop = () => controller.close();
                    options.signal.addEventListener('abort', () => {
                        lab.closed = (lab.closed || 0) + 1;
                        controller.error(options.signal.reason);
                    }, {once:true});
                }
            });
            return new Response(stream, {headers:{'Content-Type':'text/event-stream'}});
        }
        if (name !== 'session') {
            lab.errors.push(name);
            return Response.json({}, {status:404});
        }
        lab.reads.push({session, time:Date.now(), kind:lab.next});
        lab.peak = Math.max(lab.peak, ++lab.active);
        try {
            if (lab.next === 'offline') throw new TypeError('Synthetic disconnect');
            if (lab.next === 'late') {
                // Even a transport that resolves after cancellation must not affect the new view.
                options.signal.addEventListener('abort', () => lab.aborted = true, {once:true});
                await new Promise(resolve => lab.finish = resolve);
                return Response.json(lab.snapshot(session, 'busy'));
            }
            if (lab.next === 'hang') await new Promise((_, reject) => {
                options.signal?.addEventListener('abort', () => reject(options.signal.reason), {once:true});
            });
            if (typeof lab.next === 'number') return Response.json({error:'Fixture error'}, {status:lab.next});
            return Response.json(lab.snapshot(session, lab.next));
        } finally { lab.active--; }
    };
}
"""


def real_clock(page):
    # Use actual Chromium fetch, AbortController, key events and wall-clock delays.
    codes, times = [], []

    def session(route):
        request = route.request
        assert request.method == "GET"
        assert parse_qs(urlsplit(request.url).query)["session"] == ["clock"]
        times.append(time.monotonic())
        index = len(codes)
        status = 200 if index in (0, 5) else 503 if index < 5 else 400
        codes.append(status)
        if status != 200:
            route.fulfill(status=status, json={"error": "Synthetic read failure"})
        else:
            route.fulfill(json={
                "session": {"id": "clock", "title": "Session clock"}, "messages": [],
                "tasks": [], "questions": [], "status": {"type": "busy" if index == 0 else "idle"},
                "permissions": [{"id": "per2", "permission": "edit", "patterns": ["fixture.txt"]}] if index == 0 else []
            })

    pattern = "**/api/v1/chat/session?*"
    page.route(pattern, session)
    visit(page, "clock", "idle")
    page.get_by_role("button", name="Deny").wait_for()
    page.locator("#ocPrompt").fill("Real clock fixture")
    page.wait_for_function("document.querySelector('#ocStatus').textContent.includes('503')")
    stale(page)
    page.locator("#ocPrompt").press("Control+Enter")
    page.wait_for_function("!document.querySelector('#ocSend').disabled", timeout=30000)
    assert not page.locator("#ocRequests button").count()
    assert page.locator("#ocPrompt").input_value() == "Real clock fixture"
    page.locator("#ocRefresh").wait_for()
    page.wait_for_timeout(2400)
    assert codes == [200, 503, 503, 503, 503, 200, 400] and not page.evaluate("lab.posts.length")
    print("OC-12 wall clock GET", codes, "retry gaps (s)", [round(b-a, 2) for a,b in zip(times[1:5],times[2:6])],
          "terminal 400, POSTs 0")
    page.evaluate("location.hash = 'overview'")
    page.locator(".ki-health").wait_for()
    page.unroute(pattern, session)


def setup(page, fixture):
    unexpected = []

    def guard(route):
        unexpected.append(route.request.method)
        route.abort()

    page.route("**/api/v1/chat/**", guard)
    page.goto(fixture.base + "/#overview")
    page.locator("#key").fill(fixture.server.key)
    page.get_by_role("button", name="Unlock KI").click()
    page.locator(".ki-health").wait_for()
    page.evaluate("""id => {
        sessionStorage['kiOpenCodeDraft:A'] = 'Synthetic legacy draft';
        sessionStorage.kiOpenCodeProject = '/fixture/example';
        sessionStorage.kiOpenCodeCreatorProject = id;
        sessionStorage.kiOpenCodeCreatorRevision = 'synthetic-rev';
    }""", fixture.project)
    page.reload()
    page.locator(".ki-health").wait_for()
    page.evaluate(TRANSPORT, fixture.project)
    if page.viewport_size["width"] == 1212:
        real_clock(page)
    page.clock.install(time="2026-12-31T12:00:00Z")
    page.clock.pause_at("2026-12-31T12:01:00Z")
    return unexpected


def visit(page, session, kind):
    page.evaluate("""([session, kind]) => {
        lab.next = kind;
        location.hash = 'services/opencode/' + session;
    }""", [session, kind])
    page.locator('#ocTitle', has_text='Session ' + session).wait_for()


def tick(page, ms, kind=None):
    if kind is not None:
        page.evaluate("kind => lab.next = kind", kind)
    page.clock.fast_forward(ms)


def stale(page):
    status = page.locator("#ocStatus")
    assert "stale" in status.inner_text().lower(), status.inner_text()
    assert page.locator("#ocSend").is_disabled() and page.locator("#ocCancel").is_disabled()
    assert not page.locator("#ocRequests button:enabled").count()
    assert page.locator("#ocPrompt").is_editable()


def layout(page, name):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    assert page.locator("#ocStatus").get_attribute("role") == "status"
    assert page.locator("#ocAgent option").all_inner_texts() == ["Plan"]
    if folder := os.environ.get("KI_TEST_IMAGES"):
        file = Path(folder) / f"{name}-{page.viewport_size['width']}.png"
        page.screenshot(path=file, full_page=True)


def recovery(page):
    visit(page, "A", "busy")
    deny = page.get_by_role("button", name="Deny", exact=True)
    deny.wait_for()
    assert deny.is_enabled() and page.locator("#ocCancel").is_enabled()
    prompt = page.locator("#ocPrompt")
    draft = "Synthetic draft\n  keep spacing  "
    assert prompt.input_value() == "Synthetic legacy draft"
    prompt.fill(draft)
    page.locator("[data-custom]").fill("Synthetic answer")
    for delay in (1800, 1000, 2000, 4000):
        tick(page, delay, 503)
        assert deny.is_disabled(), "Stale Deny remains actionable"
        stale(page)
        assert prompt.input_value() == draft
        assert page.locator("#ocTranscript").inner_text().endswith("Transcript A")
    layout(page, "stale")
    tick(page, 8000, "idle")
    assert page.evaluate("lab.reads.map(r=>r.kind)") == ["busy", 503, 503, 503, 503, "idle"]
    assert not page.locator("#ocRequests button").count()
    assert page.locator("#ocSend").is_enabled() and page.locator("#ocCancel").is_disabled()
    assert prompt.input_value() == draft
    assert "stale" not in page.locator("#ocStatus").inner_text().lower()
    tick(page, 1800, "busy")
    page.locator("[data-custom]").fill("Retained answer")
    tick(page, 1800, "hang")
    tick(page, 3000)
    stale(page)
    assert deny.is_disabled()
    tick(page, 7000)
    assert page.evaluate("lab.active") == 0
    tick(page, 8000, "busy")
    assert deny.is_enabled() and page.locator("#ocRequests button:enabled").count() == 3
    assert page.locator("[data-custom]").input_value() == "Retained answer"
    visit(page, "B", 503)
    stale(page)
    prompt.fill("First read draft")
    tick(page, 8000, "idle")
    assert prompt.input_value() == "First read draft" and page.locator("#ocSend").is_enabled()
    assert page.evaluate("lab.posts.length") == 0
    print("OC-09 busy → 503 × 4 → idle, exact draft, vanished and retained decisions, stall and initial error passed. POSTs 0")


def reads(page):
    return page.evaluate("lab.reads.length")


def retry_policy(page):
    visit(page, "A", 503)
    start = reads(page)
    for index, delay in enumerate((1000, 2000, 4000, 8000, 8000)):
        page.evaluate("lab.burst()")
        tick(page, delay-1)
        assert reads(page) == start + index, "Backoff bypassed"
        tick(page, 1)
        assert reads(page) == start + index + 1, "Scheduled retry missing"
    stale(page)
    times = page.evaluate("lab.reads.slice(-6).map(r=>r.time)")
    delays = [b-a for a, b in zip(times, times[1:])]
    assert delays == [1000, 2000, 4000, 8000, 8000], delays
    page.evaluate("lab.burst()")
    tick(page, 60000)
    assert reads(page) == start + 5
    retry = page.get_by_role("button", name="Refresh session")
    assert retry.is_visible()
    layout(page, "stopped")
    for code in (400, 403, 500):
        before = reads(page)
        page.evaluate("lab.next = 'idle'")
        retry.press("Enter")
        # The clock controls timers, not the browser's asynchronous response body.
        expect(page.locator("#ocStatus")).to_have_text("Ready for a task")
        assert reads(page) == before + 1 and not retry.is_visible()
        tick(page, 1800, code)
        page.evaluate("lab.burst()")
        tick(page, 60000)
        assert reads(page) == before + 2 and retry.is_visible()
        assert str(code) in page.locator("#ocStatus").inner_text()
    page.evaluate("lab.next = 'idle'")
    retry.click()
    expect(page.locator("#ocStatus")).to_have_text("Ready for a task")
    for fault in ("offline", 502, 504):
        tick(page, 1800, fault)
        stale(page)
        tick(page, 1000, "idle")
        assert page.locator("#ocSend").is_enabled()
    print("OC-10 retry intervals (ms)", delays, "then stopped. Manual reads only, 400/403/500 stopped. Offline/502/504 recovered")

    # The stream can accelerate a healthy poll but cannot overlap a pending read.
    before = reads(page)
    page.evaluate("lab.burst()")
    tick(page, 220, "hang")
    page.evaluate("lab.burst()")
    tick(page, 2000)
    assert reads(page) == before + 1 and page.evaluate("lab.active") == 1
    tick(page, 8000)
    tick(page, 1000, "idle")
    page.evaluate("lab.drop()")
    tick(page, 1800)
    assert reads(page) == before + 3
    page.evaluate("""() => {
        lab.hide = hidden => {
            Object.defineProperty(document, 'hidden', {configurable:true, value:hidden});
            document.dispatchEvent(new Event('visibilitychange'));
        };
        lab.hide(true);
    }""")
    before = reads(page)
    tick(page, 60000)
    assert reads(page) == before
    page.evaluate("lab.hide(false)")
    tick(page, 1800)
    assert reads(page) > before and page.evaluate("lab.peak") == 1
    print("OC-10 maximum concurrent active snapshots 1. Burst, dropped stream, simulated hidden tab passed")


def navigate(page):
    tick(page, 1800, "late")
    page.locator("#ocPrompt").fill("Draft A")
    closed = page.evaluate("lab.closed")
    visit(page, "B", "idle")
    page.locator("#ocPrompt").fill("Draft B")
    assert page.evaluate("lab.aborted && lab.closed") == closed + 1
    page.evaluate("lab.finish()")
    assert page.locator("#ocTitle").inner_text() == "Session B"
    assert page.locator("#ocPrompt").input_value() == "Draft B"
    assert "Transcript B" in page.locator("#ocTranscript").inner_text()
    assert not page.locator("#ocRequests button").count()
    tick(page, 1800, 503)
    before = reads(page)
    page.evaluate("location.hash = 'overview'")
    page.locator(".ki-health").wait_for()
    tick(page, 30000)
    assert reads(page) == before
    assert page.evaluate("lab.closed") == closed + 2
    visit(page, "A", "idle")
    assert page.locator("#ocPrompt").input_value() == "Draft A"
    tick(page, 1800, 401)
    page.locator("#kiUnlock").wait_for()
    before = reads(page)
    tick(page, 30000)
    assert reads(page) == before and not page.locator("#ocPrompt").count()
    assert page.evaluate("lab.posts.length") == 0
    print("OC-10 late A ignored in B, navigation cancelled backoff and streams, 401 locked. POSTs 0")


def allow(page, action):
    page.evaluate("action => lab.allow = action", action)


def finish(page, action, result):
    page.evaluate("([name,result]) => lab.pending[name](result)", [action, result])


def writes(page, fixture):
    page.evaluate("lab.next = 'idle'")
    page.locator("#key").fill(fixture.server.key)
    page.get_by_role("button", name="Unlock KI").click()
    prompt = page.locator("#ocPrompt")
    send = page.locator("#ocSend")
    review = page.get_by_role("button", name="Review complete")
    prompt.fill("First prompt")
    allow(page, "prompt")
    prompt.press("Control+Enter")
    prompt.press("Meta+Enter")
    page.evaluate("lab.burst()")
    tick(page, 220)
    assert send.is_disabled()
    prompt.fill("Newer edit")
    visit(page, "B", "idle")
    assert prompt.input_value() == "Draft B"
    visit(page, "A", "idle")
    assert send.is_disabled(), "Same scope lost its pending guard on Back"
    assert prompt.input_value() == "Newer edit"
    finish(page, "prompt", 200)
    tick(page, 1800)
    assert send.is_enabled() and prompt.input_value() == "Newer edit"
    first = page.evaluate("lab.posts[0].body")
    assert first["agent"] == "plan" and first["text"] == "First prompt"
    assert first["creator_project"] == fixture.project and first["creator_revision"] == "synthetic-rev"

    allow(page, "prompt")
    send.dblclick()
    tick(page, 1800, "late")
    finish(page, "prompt", "lost")
    assert "may have" in page.locator("#ocWriteStatus").inner_text()
    page.evaluate("lab.finish()")
    assert review.is_disabled(), "A read started before the outcome cannot unlock retry"
    tick(page, 1800, 503)
    assert send.is_disabled() and review.is_disabled()
    tick(page, 1000, "idle")
    assert send.is_disabled() and review.is_enabled()
    layout(page, "review")
    assert prompt.input_value() == "Newer edit"
    review.press("Enter")
    assert send.is_enabled() and page.evaluate("lab.posts.length") == 2
    allow(page, "prompt")
    prompt.press("Meta+Enter")
    finish(page, "prompt", 200)
    expect(prompt).to_have_value("")
    tick(page, 1800, "busy")

    deny = page.get_by_role("button", name="Deny", exact=True)
    answer = page.get_by_role("button", name="Send answers")
    dismiss = page.get_by_role("button", name="Dismiss")
    page.locator("[data-custom]").fill("Synthetic answer")
    allow(page, "permission")
    deny.dblclick()
    assert answer.is_enabled()
    allow(page, "question")
    answer.dblclick()
    page.evaluate("lab.burst()")
    tick(page, 220)
    assert all(b.is_disabled() for b in (deny, answer, dismiss))
    finish(page, "permission", 200)
    finish(page, "question", 400)
    assert all(b.is_disabled() for b in (deny, answer, dismiss))
    tick(page, 1800, "question")
    assert not deny.count()
    assert answer.is_disabled() and review.is_enabled()
    review.click()
    assert page.locator("[data-custom]").input_value() == "Synthetic answer"
    allow(page, "dismiss")
    dismiss.dblclick()
    assert answer.is_disabled() and dismiss.is_disabled()
    finish(page, "dismiss", "lost")
    tick(page, 1800, "idle")
    assert not page.locator("#ocRequests button").count()
    review.click()

    # Same ID in a distinct resolved folder and Creator revision.
    prompt.fill("Original scope")
    allow(page, "prompt")
    prompt.press("Control+Enter")
    page.evaluate("""() => {
        setOpenCodeProject('/fixture/other', 'other-project', 'other-rev');
        return render();
    }""")
    assert prompt.input_value() == "" and send.is_enabled()
    prompt.fill("Another folder")
    finish(page, "prompt", "lost")
    tick(page, 1800)
    assert prompt.input_value() == "Another folder" and not review.is_visible()
    page.evaluate("""id => {
        setOpenCodeProject('/fixture/example', id, 'synthetic-rev');
        return render();
    }""", fixture.project)
    assert prompt.input_value() == "Original scope" and review.is_enabled()
    review.click()
    posts = page.evaluate("lab.posts")
    assert [p["action"] for p in posts] == ["prompt"] * 3 + ["permission","question","dismiss","prompt"]
    assert all(p["body"]["project"] == "/fixture/example" and p["body"]["session"] == "A" for p in posts)
    assert posts[3]["body"]["reply"] == "reject" and posts[3]["body"]["request"] == "per1"
    assert posts[4]["body"]["answers"] == [["Synthetic answer"]] and posts[5]["body"]["reject"]
    assert not page.evaluate("Object.keys(lab.pending).length")
    print("OC-11 POSTs prompt 4 (including explicit resubmit), denial 1, answer 1, dismissal 1. Duplicate/replayed 0")
    print("OC-11 delayed success, 400, lost replies, edit retention, pending navigation and scope isolation passed")


def exercise(page, fixture):
    unexpected = setup(page, fixture)
    width = page.viewport_size["width"]
    mode = "dark" if width == 390 else "light"
    page.get_by_label("Appearance").select_option(mode)
    assert page.locator("html").get_attribute("data-appearance") == mode
    print("OC-12 viewport", width, "×", page.viewport_size["height"], mode, "reduced motion")
    recovery(page)
    retry_policy(page)
    navigate(page)
    writes(page, fixture)
    assert not unexpected and not page.evaluate("lab.errors")


def narrow(page, fixture):
    page.set_viewport_size({"width":390, "height":844})
    exercise(page, fixture)


if __name__ == "__main__":
    for check in (exercise, narrow):
        ui.exercise = check
        ui.main()
