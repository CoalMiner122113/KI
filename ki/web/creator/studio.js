'use strict';

const specStudio = (() => {
let changeIndex, changeRecord, changeImport, source, params, session, chat, key, historical;
let queueReview, pendingPreview, reviewTimer, reviewResult, busy = false;
let reviewRequest = 0;
const val = id => $(id).value;
const input = field, sec = section;
const row = (name, value) => '<div class="entry"><span>' + name + '</span><span>' + value + '</span></div>';
const badge = esc;
const link = (path, title) => '<a target="_top" href="/#' + esc(path) + '">' + esc(title) + '</a>';
const btn = (title, command, primary = false) => '<button type="button" data-studio="' + esc(command) +
    '"' + (primary ? ' class="primary"' : '') + '>' + esc(title) + '</button>';
async function request(route, data) {
    const res = await fetch('/api/v1/' + route, {method: data === undefined ? 'GET' : 'POST',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
    if (res.status === 401) { kiAuth.authenticated = false; showUnlock(); throw Error('Unlock Creator to continue.'); }
    const body = await res.json();
    if (!res.ok) throw Error(body.error || 'Creator request failed');
    return body;
}
function changeOptions(items, selected) {
    return items.map(item => '<option value="' + esc(item.id) + '"' +
        (item.id === selected ? ' selected' : '') + '>' + esc(item.title || item.id) + '</option>').join('');
}

function changeRequirements(markdown) {
    const match = /^```ki-build-plan[ \t]*\n([\s\S]*?)^```[ \t]*$/m.exec(markdown);
    if (!match) return input('Requirements · Markdown', 'changeText', markdown, true);
    let builds;
    try { builds = JSON.parse(match[1]); } catch { /* Keep incomplete edits accessible. */ }
    if (!Array.isArray(builds) || builds.some(b => !b?.spec)) {
        return input('Requirements · Markdown', 'changeText', markdown, true);
    }
    return input('Requirements · Markdown', 'changeText', markdown.slice(0, match.index).trimEnd(), true) +
        sec('Proposed components', builds.map(b => {
            const checks = (b.spec.acceptance || []).map(check => '<li>' + esc(check) + '</li>').join('');
            const fixture = b.kind === 'tool' ? row('Example input', '<code>' + esc(pretty(b.sample)) + '</code>') +
                row('Expected result', '<code>' + esc(pretty(b.expected)) + '</code>') : row('Loopback port', esc(b.port));
            return '<h3>' + esc(b.kind + '/' + b.id) + '</h3><p>' + esc(b.spec.purpose) + '</p>' +
                row('Permissions', esc((b.spec.permissions || []).join(', ') || 'None')) + fixture +
                (checks ? '<ul>' + checks + '</ul>' : '');
        }).join('') + '<details><summary>Edit full component contracts</summary>' +
        input('Canonical Markdown', 'changePlan', markdown.slice(match.index), true) + '</details>');
}

function editedRequirements() {
    if (!$('changePlan')) return val('changeText');
    const original = editorBase.markdown || '';
    const index = original.search(/^```ki-build-plan[ \t]*$/m);
    const before = original.slice(0, index);
    const edited = val('changeText');
    return (edited === before.trimEnd() ? before : edited.trimEnd() + '\n\n') + val('changePlan');
}

function changeEditor(draft) {
    const targetIds = [...new Set([...changeIndex.targets.map(t => t.id), ...(draft.targets || [])])];
    return sec('Requirements', input('Title', 'changeTitle', draft.title || '') +
        changeRequirements(draft.markdown || '') +
        '<fieldset><legend>Target components</legend>' + targetIds.map(id =>
            '<label><input type="checkbox" name="changeTarget" value="' + esc(id) + '"' +
            ((draft.targets || []).includes(id) ? ' checked' : '') + '> ' + esc(id) + '</label>').join('') + '</fieldset>' +
        input('Acceptance criteria · one per line', 'changeCriteria', (draft.criteria || []).join('\n'), true) +
        input('Decisions · one per line', 'changeDecisions', (draft.decisions || []).join('\n'), true) +
        input('Dependencies · one target <- prerequisite per line', 'changeDeps',
            (draft.dependencies || []).map(edge => edge.target + ' <- ' + edge.requires).join('\n'), true) +
        input('Open questions · one per line', 'changeQuestions', (draft.questions || []).join('\n'), true) +
        (!chat.proposal ? actions(btn(changeRecord ? 'Save revision' : 'Save draft', 'change/save', true)) : ''));
}

function changeJobs(record) {
    return (record.execution?.groups || []).map((job, i) => {
        const details = row(esc(job.repository), badge(job.state)) +
            '<p>' + job.targets.map(esc).join(' · ') + '</p>' +
            (job.baseline ? row('Starting commit', '<code>' + esc(job.baseline) + '</code>') : '') +
            (job.reason ? '<p role="status">' + esc(job.reason) + '</p>' : '') +
            (job.builder_run ? row('Builder result', link('runs/' + job.builder_run, job.builder_state || 'Open run')) : '');
        let controls = job.release ? row('Published release', esc(job.targets[0] + ' v' + job.release.version) +
            (job.release.source_commit ? ' · ' + esc(job.release.source_commit) : '')) : '';
        if (job.skill && job.candidate) {
            controls += row('Candidate', link((job.skill === 'build-service' ? 'serviceBuilder/' : 'tools/') + job.candidate,
                'Review ' + job.candidate));
            if (job.check_run) controls += row('Example check', link('runs/' + job.check_run, 'View check run'));
            if (job.checks?.length) controls += row('Checks', job.checks.map(esc).join(' · '));
        }
        controls += job.state === 'blocked' ? btn('Request retry in chat', 'retry-prompt/' + i) : '';
        if (job.commit) {
            controls += row('Candidate commit', '<code>' + esc(job.commit) + '</code>') +
                row('Review worktree', '<code>' + esc(job.worktree) + '</code>') +
                '<ul>' + job.files.map(name => '<li>' + esc(name) + '</li>').join('') + '</ul>' +
                '<p>' + job.checks.map(esc).join(' · ') + '</p>';
            controls += '<label>Criterion<select id="criterion' + i + '">' +
                changeOptions(record.criteria.map(id => ({id}))) + '</select></label>' +
                input('Observed result and evidence', 'observation' + i, '', true) +
                btn('Record criterion evidence', 'change/evidence/' + i) +
                btn('Apply reviewed commit on Mac', 'change/integrate/' + i) +
                '<label>Delivered component<select id="delivered' + i + '">' +
                changeOptions(job.targets.map(id => ({id}))) + '</select></label>' +
                btn('Record delivery observation', 'change/delivery/' + i);
            controls += '<pre>' + esc(pretty({criteria: job.criteria, delivery: job.delivery})) + '</pre>';
        }
        return sec('Execution', details + controls);
    }).join('');
}

function changeFields() {
    const lines = id => val(id).split('\n').map(s => s.trim()).filter(Boolean);
    return {title: val('changeTitle'), markdown: editedRequirements(),
        targets: [...document.querySelectorAll('[name=changeTarget]:checked')].map(el => el.value).sort(),
        criteria: lines('changeCriteria'), decisions: lines('changeDecisions'), dependencies: lines('changeDeps').map(line => {
            const [target, requires, extra] = line.split('<-').map(part => part.trim());
            if (!target || !requires || extra !== undefined) throw Error('Enter dependencies as target <- prerequisite.');
            return {target, requires};
        }), questions: lines('changeQuestions')};
}

let editorBase;
function persist() { sessionStorage.setItem(key, JSON.stringify(chat)); }
function studioURL(id, revision) {
    return '#/studio/' + encodeURIComponent(id) + (revision ? '/revision=' + revision : '');
}
function rememberOperation(action, data) {
    const identity = JSON.stringify([action, data]);
    if (chat.operation?.identity !== identity) {
        chat.operation = {identity, id:crypto.randomUUID()};
        persist();
    }
    return chat.operation.id;
}
async function open(id, query, token) {
    const options = new URLSearchParams(query || '');
    const index = await request('changes');
    if (navigation !== token) return;
    const latest = id && id !== 'new' ? await request('changes/' + encodeURIComponent(id)) : null;
    const old = latest && options.has('revision') && Number(options.get('revision')) !== latest.revision;
    const record = old ? await request('changes/' + encodeURIComponent(id) + '?revision=' + encodeURIComponent(options.get('revision'))) : latest;
    let reference = options.has('library') ? await request('changes/library/' + encodeURIComponent(options.get('library'))) : null;
    if (!record && options.has('builder')) {
        const kind = options.get('component');
        if (!['tool','service'].includes(kind)) throw Error('Unknown builder kind');
        const builds = await request('build-specs/' + kind);
        const saved = builds.find(item => item.id === options.get('builder'));
        if (!saved) throw Error('Saved contract unavailable');
        const body = JSON.parse(saved.body);
        reference = {title:body.spec.name, markdown:body.spec.markdown, criteria:body.spec.acceptance,
            targets:[kind + '/' + body.id], builder_revision:saved.id};
    }
    if (navigation !== token) return;
    session = token;
    clearTimeout(reviewTimer);
    reviewResult = null;
    busy = false;
    pendingPreview = null;
    queueReview = null;
    params = options;
    changeRecord = record;
    historical = old;
    changeIndex = index;
    source = reference;
    key = 'ki.studio.' + (record ? record.id + '.' + record.revision : 'idea.' + options);
    chat = JSON.parse(sessionStorage.getItem(key) || 'null') || {messages:record?.creator_conversation || [], provider:'local', prompt:'',
        project:record?.project || reference?.project || options.get('project') || '', name:''};
    changeImport = chat.importBase || null;
    draw();
    if (chat.draftReview) refreshReview(token).catch(err => reviewConnectionError(token, err));
}

function draw() {
    const r = changeRecord;
    const title = r?.title || source?.title || (params.has('component') ? 'New ' + params.get('component') + ' idea' : 'What would you like to build?');
    const recent = [];
    if (!r && !source) {
        for (let i = 0; i < sessionStorage.length; i++) {
            const savedKey = sessionStorage.key(i);
            if (!savedKey?.startsWith('ki.studio.idea.') || savedKey === key) continue;
            const saved = JSON.parse(sessionStorage.getItem(savedKey));
            const title = saved.messages?.[0]?.text || saved.prompt;
            if (title) recent.push('<li><a href="#/studio/new/' + esc(savedKey.slice('ki.studio.idea.'.length)) +
                '">' + esc(title.slice(0,90)) + '</a></li>');
        }
    }
    const messages = chat.messages.map(m => '<article class="studio-message ' + (m.role === 'user' ? 'from-user' : 'from-ki') + '"><strong>' +
        (m.role === 'user' ? 'You' : 'KI') + '</strong>' + creatorSpecReader.markdownBody(m.text) + '</article>').join('');
    const draft = chat.proposal || r || source || {targets:params.has('target') ? [params.get('target')] : []};
    editorBase = draft;
    const owner = changeIndex.projects.find(p => p.id === r?.project)?.title;
    const context = r ? '<p class="muted">' + esc(owner || r.project) + ' · Revision ' + r.revision + ' · ' + esc(r.status) + '</p>' :
        source ? '<p class="muted">Using ' + esc(source.title) + ' as the source for a new change.</p>' : '';
    const ownerId = r?.project || chat.project;
    const projectLink = changeIndex.projects.some(p => p.id === ownerId && ownerId !== 'ki') ?
        '<a target="_top" href="/creator/' + route(ownerId,'review','project-spec') + '">Project workspace</a>' : '';
    const recordLink = r ? link('specs/' + r.id + '/' + r.revision, 'Read saved spec') : '<a target="_top" href="/#specs">Browse specs</a>';
    const proposed = chat.proposal ? '<section class="studio-proposal"><h2>Proposed revision</h2>' +
        creatorSpecReader.markdownBody(draft.markdown) + ['criteria','decisions','questions','targets','dependencies'].map((k,i) =>
            draft[k]?.length ? '<h3>' + ['Acceptance criteria','Decisions','Open questions','Targets','Dependencies'][i] + '</h3><ul>' +
            draft[k].map(v => '<li>' + esc(k === 'dependencies' ? v.target + ' requires ' + v.requires : v) + '</li>').join('') + '</ul>' : '').join('') + '</section>' : '';
    const sourceView = r || source ? '<details class="studio-details"><summary>Source spec</summary>' +
        creatorSpecReader.markdownBody((r || source).markdown) + '</details>' : '';
    const project = !r ? '<label class="field">Owning project<select id="studioProject">' +
        '<option value="">Choose a project</option><option value="new">Create a project…</option>' +
        changeOptions(changeIndex.projects,chat.project) + '</select></label>' +
        '<div id="studioNameRow"' + (chat.project === 'new' ? '' : ' hidden') + '>' + field('New project name','studioName',chat.name) + '</div>' : '';
    const review = r && !historical ? '<section class="studio-review"><h2>Saved revision ' + r.revision + '</h2>' +
        (r.questions.length ? '<h3>Open questions</h3><ul>' + r.questions.map(q=>'<li>'+esc(q)+'</li>').join('')+'</ul>' +
            btn('Discuss the next question','question') : '') +
        (r.approval ? row('Approved Git commit',esc(r.approval.commit)) :
            r.questions.length ? '' : !r.targets.length || !r.criteria.length ? '<p>Add a target and testable acceptance criteria before approval.</p>' :
            btn('Review for queue','queue-prompt') + '<small>Send /queue to review scope and criteria before confirming.</small>') +
        (r.approval ? btn('Refresh execution','refresh') : '') + changeJobs(r) + '</section>' : '';
    const viewer = btn('View Markdown file…','view-file') +
        '<input id="changeFile" hidden type="file" accept=".md,.markdown,text/markdown,text/plain">';
    const edit = (chat.proposal ? project : '') + '<details class="studio-details" id="studioEditor"><summary>' +
        (chat.proposal ? 'Edit proposed requirements' : 'Edit requirements') + '</summary>' +
        (chat.proposal ? '' : project) + changeEditor(draft) + '</details>' +
        (chat.proposal ? actions(btn(changeRecord ? 'Save proposed revision' : 'Save proposed spec','change/save',true)) : '');
    const settings = '<details class="studio-details"><summary>Cloud model settings</summary>' +
        field('OpenAI model','cloudModel',changeIndex.settings?.model) +
        '<label class="field">API key · Mac Keychain<input id="cloudKey" type="password" autocomplete="off"></label>' +
        btn('Save cloud settings','settings') + '</details>';
    const hasInput = chat.messages.length || chat.proposal || r || source || chat.prompt;
    $('app').innerHTML = '<div class="studio"><div class="studio-bar">' + recordLink + projectLink +
        '<a href="#/studio/new/idea=' + crypto.randomUUID() + '">New conversation</a></div><h1>' + esc(title) + '</h1>' + context +
        (historical ? '<p>This revision is historical. <a href="' + studioURL(r.id) + '">Open the latest revision to edit</a>.</p>' : '') +
        '<div class="studio-thread" aria-label="Conversation">' + messages + '</div>' +
        '<form id="studioComposer"><label for="studioPrompt">' + (messages ? 'Reply to KI' : 'Message KI') + '</label>' +
        '<textarea id="studioPrompt" maxlength="16000" placeholder="Describe the idea, a problem to solve, or a question about the spec.">' + esc(chat.prompt) +
        '</textarea><div class="studio-controls"><select id="studioProvider" aria-label="Authoring model"><option value="local">Local model</option><option value="openai">OpenAI</option></select>' +
        '<button class="primary" type="submit">Send</button>' +
        (!historical ? btn('Draft from conversation','draft') : '') + '</div></form>' +
        '<p id="studioStatus" role="status"></p><p id="error" role="alert" hidden></p><div id="studioPreview"></div>' +
        '<div id="studioQA"></div><div id="studioDraftTools">' +
        proposed + sourceView + (!historical ? viewer + edit + review : '') + '</div>' +
        (r?.pending_proposals || []).map(p=>'<details><summary>Unapplied proposal</summary>'+creatorSpecReader.markdownBody(p.proposal?.markdown || '')+'</details>').join('') +
        (recent.length ? '<details class="studio-details"><summary>Other ideas in this tab</summary><ul>' + recent.join('') + '</ul></details>' : '') +
        settings + '</div>';
    const thread = document.querySelector('.studio-thread');
    thread.scrollTop = thread.scrollHeight;
    $('studioProvider').value = chat.provider;
    if ($('studioProject')) $('studioProject').value = chat.project;
    const draftButton = document.querySelector('[data-studio="draft"]');
    if (draftButton) draftButton.disabled = !hasInput;
    drawReview();
}

function reviewActive(result) {
    return ['running','confirm'].includes(result?.status);
}

function drawReview() {
    if (!reviewResult) return;
    const result = reviewResult;
    $('studioComposer').inert = reviewActive(result);
    $('studioDraftTools').inert = reviewActive(result);
    const phases = {drafting:'Drafting requirements', reviewing:'Reviewing draft',
        interface:'Defining the component interface', fixture:'Preparing the acceptance example'};
    const labels = {running:phases[result.phase] || 'Drafting requirements',
        confirm:'Review what KI will send to OpenAI', passed:'Draft passed QA',
        blocked:'Draft needs further revision', 'needs-input':'Product decision needed',
        cancelled:'Draft review cancelled', interrupted:'Draft review interrupted', failed:'Draft review stopped'};
    const lines = (values, label) => values.length ? '<p>' + label + '</p><ul>' +
        values.map(value => '<li>' + esc(value) + '</li>').join('') + '</ul>' : '';
    const reports = result.passes.map(pass => '<details><summary>Pass ' + pass.number +
        (pass.score === null ? (pass.validation_errors.length ? ' · Validation failed' : ' · No score') : ' · ' + pass.score + '%') +
        '</summary>' + lines(pass.validation_errors, 'KI validation') + lines(pass.blockers || [], 'QA blockers') +
        lines(pass.findings, 'QA findings') +
        lines(pass.questions, 'Questions for you') + '</details>').join('');
    const heading = labels[result.status] || result.status;
    $('studioQA').innerHTML = '<section class="studio-review" aria-label="Draft QA"><h2>' + esc(heading) + '</h2>' +
        '<p role="status">' + esc(result.model) + ' · ' +
        (result.status === 'running' ? 'Pass ' + result.pass : result.passes.length + ' completed') +
        ' of ' + result.limit + (result.component && reviewActive(result) ? ' · ' + esc(result.component) : '') +
        '</p>' + reports +
        (result.error ? '<p role="alert">' + esc(result.error) + '</p>' : '') +
        (result.outbound ? '<details open><summary>Exact outbound context</summary><pre>' +
            esc(result.outbound.messages.map(m => m.role + '\n' + m.content).join('\n\n')) +
            '</pre></details>' + btn('Send reviewed context','review-confirm',true) : '') +
        (reviewActive(result) ? btn('Cancel draft review','review-stop') : '') +
        (!reviewActive(result) && result.status !== 'passed' && result.proposal ?
            '<details><summary>Best draft for review</summary>' + creatorSpecReader.markdownBody(result.proposal.markdown) + '</details>' : '') +
        (!result.proposal && result.rejected_output ? '<details><summary>Last rejected output</summary><pre>' +
            esc(typeof result.rejected_output === 'string' ? result.rejected_output :
                pretty(result.rejected_output)) + '</pre></details>' : '') + '</section>';
}

function reviewConnectionError(token, err) {
    if (token !== navigation) return;
    reviewResult = null;
    $('studioQA').innerHTML = '<p role="alert">' + esc(err.message) + '</p>' + btn('Reconnect to draft review','review-refresh');
}

async function refreshReview(token) {
    clearTimeout(reviewTimer);
    const pending = chat.draftReview, version = ++reviewRequest;
    if (!pending || token !== navigation) return;
    const result = pending.data ? await request('changes/studio-review-start', pending.data) :
        await request('changes/studio-review-status', {request_id:pending.id});
    if (token !== navigation || pending !== chat.draftReview || reviewRequest !== version) return;
    if (pending.data) delete pending.data;
    receiveReview(result, token);
}

function receiveReview(result, token) {
    const changed = JSON.stringify(reviewResult) !== JSON.stringify(result);
    reviewResult = result;
    if (!reviewActive(result) && !chat.draftReview.finished) {
        chat.draftReview.finished = true;
        if (result.status === 'passed') {
            const proposal = result.proposal;
            chat.proposal = {...proposal, title:changeRecord?.title || source?.title ||
                (proposal.markdown.match(/^#\s+(.+)$/m)?.[1] || chat.messages[0]?.text || 'New spec').slice(0,160)};
            chat.messages.push({role:'assistant',text:'Draft passed QA and is ready to review and save.'});
        } else if (result.status === 'needs-input') {
            chat.messages.push({role:'assistant',text:('I need your input before finishing the draft.\n\n' +
                result.questions.map(question => '- ' + question).join('\n')).slice(0,16000)});
        }
        persist(); draw();
    } else if (changed) {
        persist(); drawReview();
    }
    if (reviewActive(result))
        reviewTimer = setTimeout(() => refreshReview(token).catch(err => reviewConnectionError(token,err)), 1200);
}
function payload(mode) {
    const text = val('studioPrompt').trim();
    if (!text && mode === 'discuss') throw Error('Enter a message for KI.');
    const messages = chat.messages.slice(-60);
    let size = messages.reduce((sum,m) => sum + m.text.length, 0);
    while (size > 75000) size -= messages.shift().text.length;
    return {mode, provider:chat.provider, messages, prompt:text || 'Draft the first version we discussed. Keep unresolved assumptions in open questions.',
        ...(changeRecord ? {id:changeRecord.id,base_revision:changeRecord.revision} : {
            title:source?.title || 'New ' + (params.get('component') || 'project') + ' idea',
            targets:source?.targets || (params.has('target') ? [params.get('target')] : []),
            ...(params.has('library') ? {library:params.get('library')} : {}),
            ...(params.has('builder') ? {builder_revision:params.get('builder')} : {}),
            ...(chat.project && chat.project !== 'new' ? {project:chat.project} : {})})};
}
async function turn(mode, confirmed) {
    const data = payload(mode), token = session;
    const previous = chat.proposal || (reviewResult?.status === 'needs-input' ? reviewResult.proposal : null);
    if (previous) data.proposal = Object.fromEntries(Object.entries(previous).filter(([k]) =>
        ['title','markdown','criteria','questions','decisions','targets','dependencies'].includes(k)));
    if ($('changeTitle') && JSON.stringify(changeFields()) !== JSON.stringify(editorFields()))
        throw Error('Save your manual edits before sending another message.');
    if (chat.messages.length >= 254 || chat.messages.reduce((n,m) => n+m.text.length,0) > 467000)
        throw Error('Save this conversation with its spec and start a new conversation.');
    if (mode === 'draft') {
        const id = crypto.randomUUID();
        chat.draftReview = {id, data:{...data, request_id:id}};
        chat.messages.push({role:'user',text:data.prompt});
        chat.prompt = ''; queueReview = null; pendingPreview = null;
        reviewResult = null;
        persist(); draw();
        try { await refreshReview(token); }
        catch (err) { reviewConnectionError(token, err); }
        return;
    }
    if (chat.provider === 'openai') {
        if (!confirmed) {
            const preview = await request('changes/studio-preview', data);
            if (token !== navigation) return;
            pendingPreview = {mode, identity:JSON.stringify(data), digest:preview.preview_digest};
            $('studioPreview').innerHTML = '<h2>Review OpenAI context</h2><p>' + esc(preview.model) + '</p><pre>' +
                esc(preview.messages.map(m=>m.content).join('\n\n')) + '</pre>' + btn('Send reviewed context','confirm',true);
            return;
        }
        if (pendingPreview?.identity !== JSON.stringify(data)) throw Error('The conversation changed. Preview the context again.');
        data.preview_digest = pendingPreview.digest;
    }
    const result = await request('changes/studio-turn', data);
    if (token !== navigation) return;
    chat.messages.push({role:'user', text:data.prompt});
    chat.messages.push({role:'assistant',text:result.reply});
    chat.prompt = ''; pendingPreview = null; persist(); draw();
}
function editorFields() {
    const base = editorBase;
    return {title:base.title || '',markdown:base.markdown || '',targets:[...(base.targets || [])].sort(),
        criteria:base.criteria || [],decisions:base.decisions || [],dependencies:base.dependencies || [],questions:base.questions || []};
}
async function save() {
    let data = {...changeFields(), creator_conversation:chat.messages};
    if (params.has('library') && source) {
        const reference = 'Source spec: ' + source.title + ' (' + (source.path || source.revision || source.id) + ')';
        if (!data.markdown.includes(reference)) data.markdown += '\n\n' + reference;
    }
    if (!data.title.trim()) throw Error('Name the spec before saving.');
    if (changeImport) data = {...data,...changeImport};
    const token = session, conversation = chat, oldKey = key;
    const mode = changeImport ? 'import' : changeRecord ? 'save' : 'create';
    if (!changeRecord && !changeImport?.id) {
        let project = chat.project;
        if (!project) throw Error('Choose the project that will own this spec.');
        if (project === 'new') {
            if (!chat.name.trim()) throw Error('Name the new project.');
            if (chat.creation?.title !== chat.name.trim()) chat.creation = {title:chat.name.trim(),operation:crypto.randomUUID()};
            persist();
            const created = await request('creator/create', chat.creation);
            if (token !== navigation) return;
            project = chat.project = created.id; persist();
        }
        data.project = project;
        if (source?.builder_revision) data.builder_revision = source.builder_revision;
    } else if (changeRecord) Object.assign(data,{id:changeRecord.id,base_revision:changeRecord.revision});
    const updated = await request('changes/' + mode, {...data, request_id:rememberOperation(mode,data)});
    delete conversation.proposal; delete conversation.operation; delete conversation.importBase;
    sessionStorage.removeItem(oldKey);
    sessionStorage.setItem('ki.studio.' + updated.id + '.' + updated.revision, JSON.stringify(conversation));
    if (token === navigation) {
        const next = studioURL(updated.id,updated.revision);
        if (location.hash === next) await navigate(); else location.hash = next;
    }
}
async function command(cmd) {
    const prompt = val('studioPrompt').trim();
    const r = changeRecord, token = session;
    if (cmd === 'review-refresh') return refreshReview(token);
    if (cmd === 'review-confirm' || cmd === 'review-stop') {
        clearTimeout(reviewTimer);
        ++reviewRequest;
        try {
            const result = await request('changes/studio-review-' + (cmd === 'review-confirm' ? 'confirm' : 'cancel'),
                {request_id:chat.draftReview.id, preview_digest:reviewResult?.outbound?.digest});
            if (token === navigation) receiveReview(result,token);
        } catch (err) {
            reviewConnectionError(token,err);
        }
        return;
    }
    if (chat.draftReview && !chat.draftReview.finished)
        throw Error('Wait for the draft review to finish or cancel it to continue.');
    if (cmd === 'queue-prompt' || cmd.startsWith('retry-prompt/')) {
        const command = cmd === 'queue-prompt' ? '/queue' : '/retry ' + r.execution.groups[Number(cmd.split('/')[1])].repository;
        if (prompt && prompt !== command) throw Error('Send or clear your message first.');
        chat.prompt = command; $('studioPrompt').value = command; persist();
        $('studioPrompt').focus(); return;
    }
    if ((cmd === 'send' && /^\/(queue|retry)(?:\s|$)/.test(prompt)) || cmd === 'queue-confirm') {
        if (!r || historical) throw Error('Save and open the current spec revision first.');
        if (chat.proposal || JSON.stringify(changeFields()) !== JSON.stringify(editorFields()))
            throw Error('Save your proposed edits before requesting execution.');
        const data = {id:r.id,base_revision:r.revision,prompt};
        if (cmd === 'queue-confirm') {
            if (queueReview?.prompt !== prompt) throw Error('Send the queue request again to review it.');
            const approval = {id:r.id,base_revision:r.revision,queue_token:queueReview.queue_token};
            await request('changes/queue-from-chat',{...approval,request_id:rememberOperation('queue',approval)});
        } else if (prompt.startsWith('/retry ')) {
            await request('changes/chat-retry',data);
        } else {
            const review = await request('changes/queue-review',{...data,messages:payload('discuss').messages});
            if (token !== navigation) return;
            queueReview = {...review,prompt};
            $('studioPreview').innerHTML = '<h2>Queue ' + esc(review.title) + '?</h2><p>Revision ' + review.revision +
                ' · ' + esc(review.targets.join(', ')) + '</p><ul>' + review.criteria.map(c=>'<li>'+esc(c)+'</li>').join('') +
                '</ul><details><summary>Conversation sent to the agent</summary><pre>' +
                esc([review.context.initial_request,...review.context.discussion.map(m=>m.role + ' · ' + m.text),review.context.request].filter(Boolean).join('\n\n')) +
                '</pre></details>' + btn('Confirm and queue revision ' + review.revision,'queue-confirm',true);
            $('studioPreview').scrollIntoView({block:'nearest'}); return;
        }
        if (token !== navigation) return;
        chat.messages.push({role:'user',text:prompt},{role:'assistant',text:'Queued revision ' + r.revision + ' for execution.'});
        chat.prompt = ''; persist();
        return navigate();
    }
    if (/^\/(queue|retry)(?:\s|$)/.test(prompt) && (cmd === 'draft' || cmd === 'confirm'))
        throw Error('Choose Send to review this execution request.');
    if (cmd === 'send' || cmd === 'draft' || cmd === 'confirm')
        return turn(cmd === 'confirm' ? pendingPreview.mode : cmd === 'send' ? 'discuss' : 'draft', cmd === 'confirm');
    if (cmd === 'question') {
        const question = changeRecord.questions[0];
        chat.prompt = 'Help me resolve this question: ' + question;
        $('studioPrompt').value = chat.prompt; persist();
        $('studioPrompt').scrollIntoView({block:'center'});
        return;
    }
    if (cmd === 'change/save') return save();
    if (cmd === 'settings') {
        await request('changes/settings',{model:val('cloudModel'),api_key:val('cloudKey')});
        $('cloudKey').value = ''; $('studioStatus').textContent = 'Cloud settings saved.'; return;
    }
    if (cmd === 'refresh') return navigate();
    if (historical || !r) throw Error('Open the current saved revision.');
    const [,action,index] = cmd.split('/');
    const group = r.execution.groups[Number(index)];
    await request('changes/' + action,{id:r.id,base_revision:r.revision,repository:group.repository,commit:group.commit,
        note:$('observation'+index)?.value,criterion:$('criterion'+index)?.value,target:$('delivered'+index)?.value});
    if (token === navigation) return navigate();
}
async function run(cmd) {
    if (busy) return;
    busy = true;
    const token = session;
    const pane = document.querySelector('.studio');
    pane.inert = true;
    $('studioStatus').textContent = 'Working…';
    $('error').hidden = true;
    try { await command(cmd); }
    catch (err) {
        if (token === navigation) {
            error(err.message);
            if (/llama\.cpp|local model|inference unavailable/i.test(err.message)) {
                const services = document.createElement('a');
                services.href = '/#services/llama-cpp';
                services.textContent = 'Open local model controls';
                $('error').append(' ', services);
            }
        }
    }
    finally {
        pane.inert = false;
        if (token === navigation) {
            busy = false;
            if ($('studioStatus')?.textContent === 'Working…') $('studioStatus').textContent = '';
        }
    }
}
document.addEventListener('submit', e => {
    if (e.target.id === 'studioComposer') { e.preventDefault(); run('send'); }
});
document.addEventListener('click', e => {
    const button = e.target.closest('[data-studio]');
    if (button?.dataset.studio === 'view-file') {
        if (!chat.draftReview || chat.draftReview.finished) $('changeFile').click();
    }
    else if (button) run(button.dataset.studio);
});
document.addEventListener('input', e => {
    if (e.target.id === 'studioPrompt') {
        queueReview = null;
        if (document.querySelector('[data-studio="queue-confirm"]')) $('studioPreview').replaceChildren();
        chat.prompt = e.target.value; persist();
        const button = document.querySelector('[data-studio="draft"]');
        if (button) button.disabled = !(chat.prompt || chat.messages.length || chat.proposal || changeRecord || source);
    }
    if (e.target.id === 'studioName') { chat.name = e.target.value; persist(); }
});
document.addEventListener('change', async e => {
    if (e.target.id === 'studioProvider') { chat.provider = e.target.value; persist(); }
    if (e.target.id === 'studioProject') {
        chat.project = e.target.value; persist(); $('studioNameRow').hidden = chat.project !== 'new';
    }
    if (e.target.id === 'changeFile' && e.target.files[0]) {
        try {
            const picker = e.target, f = picker.files[0];
            picker.value = '';
            if (f.size > 200000) throw Error('Choose a Markdown file smaller than 200 KB.');
            const raw = await f.text();
            if (!picker.isConnected) return;
            const dialog = document.createElement('dialog');
            dialog.className = 'markdown-preview';
            dialog.setAttribute('aria-labelledby','markdownPreviewName');
            dialog.innerHTML = '<header><h2 id="markdownPreviewName">' + esc(f.name) +
                '</h2><button type="button" data-close autofocus>Close preview</button></header>' +
                creatorSpecReader.markdownBody(raw) +
                '<footer><button type="button" class="primary" data-ask>Ask KI</button></footer>';
            document.querySelector('.studio').append(dialog);
            dialog.addEventListener('close', () => {
                dialog.remove();
                if (picker.isConnected) document.querySelector('[data-studio="view-file"]')?.focus();
            }, {once:true});
            dialog.querySelector('[data-close]').onclick = () => dialog.close();
            dialog.querySelector('[data-ask]').onclick = () => {
                try {
                    let markdown = raw, meta = {};
                    if (raw.startsWith('---\n{') && raw.includes('\n---\n\n')) {
                        const boundary = raw.indexOf('\n---\n\n');
                        meta = JSON.parse(raw.slice(4,boundary)); markdown = raw.slice(boundary + 6);
                        if (changeRecord && (meta.id !== changeRecord.id || meta.revision !== changeRecord.revision))
                            throw Error('Open the matching revision to work on this file.');
                    }
                    if ((chat.proposal || JSON.stringify(changeFields()) !== JSON.stringify(editorFields())) &&
                        !confirm('Use this file in place of the current unsaved draft?')) return;
                    changeImport = meta.id ? {id:meta.id,project:meta.project,base_revision:meta.revision} : {};
                    chat.importBase = changeImport;
                    chat.proposal = {...editorBase,...meta,title:meta.title || f.name.replace(/\.md$/i,''),markdown};
                    if (meta.project) chat.project = meta.project;
                    dialog.close(); pendingPreview = null; persist(); draw(); $('studioPrompt').focus();
                } catch (err) { dialog.close(); error(err.message); }
            };
            dialog.showModal();
        } catch(err) { error(err.message); }
    }
});
return {open};
})();
