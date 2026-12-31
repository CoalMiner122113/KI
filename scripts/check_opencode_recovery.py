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
        if (name === 'events') return Response.json({});
        if (name !== 'session') {
            lab.errors.push(name);
            return Response.json({}, {status:404});
        }
        lab.reads.push({session, time:Date.now(), kind:lab.next});
        lab.peak = Math.max(lab.peak, ++lab.active);
        try {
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


def exercise(page, fixture):
    unexpected = setup(page, fixture)
    recovery(page)
    assert not unexpected and not page.evaluate("lab.errors")


if __name__ == "__main__":
    ui.exercise = exercise
    ui.main()
