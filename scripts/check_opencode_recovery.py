"""OpenCode browser regressions. Run separately with Playwright and synthetic KI data."""

import check_interface as ui


# The browser drives the real KI UI. Only the OpenCode transport is simulated.
# Neither events nor unexpected requests may fall through to a running agent.
TRANSPORT = """
projectId => {
    const original = window.fetch;
    const lab = window.lab = {
        reads: [], posts: [], errors: [], active: 0, peak: 0, next: 'idle',
        snapshot(session, kind) {
            const pending = kind === 'busy';
            return {
                session: {id: session, title: 'Session ' + session},
                messages: [{info: {role:'assistant'}, parts:[{type:'text', text:'Transcript ' + session}]}],
                status: {type: pending ? 'busy' : 'idle'}, tasks: [],
                permissions: pending ? [{id:'per1', permission:'edit', patterns:['sample.txt']}] : [],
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
            lab.posts.push(name);
            lab.errors.push(name);
            return Response.json({}, {status:405});
        }
        if (name === 'status') return Response.json({opencode:{state:'ready'}, model:'fixture-local'});
        if (name === 'project') return Response.json({
            project:url.searchParams.get('project'), skills:[],
            sessions:['A','B'].map(id => ({id,title:'Session '+id})),
            creator_context:{project_id:projectId, project:'Fixture', revision:'synthetic-rev'}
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
        sessionStorage.kiOpenCodeProject = '/fixture/example';
        sessionStorage.kiOpenCodeCreatorProject = id;
        sessionStorage.kiOpenCodeCreatorRevision = 'synthetic-rev';
    }""", fixture.project)
    page.reload()
    page.locator(".ki-health").wait_for()
    page.evaluate(TRANSPORT, fixture.project)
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


def recovery(page):
    visit(page, "A", "busy")
    deny = page.get_by_role("button", name="Deny", exact=True)
    deny.wait_for()
    assert deny.is_enabled() and page.locator("#ocCancel").is_enabled()
    prompt = page.locator("#ocPrompt")
    draft = "Synthetic draft\n  keep spacing  "
    prompt.fill(draft)
    page.locator("[data-custom]").fill("Synthetic answer")
    for delay in (1800, 8000, 8000, 8000):
        tick(page, delay, 503)
        assert deny.is_disabled(), "Stale Deny remains actionable"
        stale(page)
        assert prompt.input_value() == draft
        assert page.locator("#ocTranscript").inner_text().endswith("Transcript A")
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
    for code in (400, 403, 500):
        before = reads(page)
        page.evaluate("lab.next = 'idle'")
        retry.press("Enter")
        assert reads(page) == before + 1 and not retry.is_visible()
        tick(page, 1800, code)
        page.evaluate("lab.burst()")
        tick(page, 60000)
        assert reads(page) == before + 2 and retry.is_visible()
        assert str(code) in page.locator("#ocStatus").inner_text()
    page.evaluate("lab.next = 'idle'")
    retry.click()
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


def exercise(page, fixture):
    unexpected = setup(page, fixture)
    recovery(page)
    retry_policy(page)
    navigate(page)
    assert not unexpected and not page.evaluate("lab.errors")


if __name__ == "__main__":
    ui.exercise = exercise
    ui.main()
