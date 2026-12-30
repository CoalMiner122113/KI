'use strict';

const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[char]);
const pretty = value => JSON.stringify(value, null, 2);
const stages = {review: 'Review Specs', task: 'Task', qa: 'QA', build: 'Build'};
const path = () => location.hash.slice(1).split('/').filter(Boolean);
const route = (project, stage = 'review', selected = 'brief') => '#/' + [project, stage, selected].join('/');
const catalogURL = (kind, id, version) => '#/catalog' +
    (kind ? '/' + kind : '') + (id ? '/' + encodeURIComponent(id) : '') + (version ? '/' + version : '');
const kindLabel = {tool: 'Tools', service: 'Services', 'ios-app': 'iOS Apps'};
const chatActions = new Set(['approve','approve-project','approve-proposal','build','approve-cycle','retry',
    'retry-cycle-task','retry-project-delivery','resume-calendar-plan','calendar-retry-build','open-repair','import-repair','check-checkout']);
const action = (label, name, primary = false) => chatActions.has(name) ?
    '<a href="/#specs/chat/' + esc(new URLSearchParams({project:state.id,reference:selected})) + '">Discuss in Specs</a>' :
    '<button type="button" data-action="' + name +
    '"' + (primary ? ' class="primary"' : '') + '>' + esc(label) + '</button>';
const actions = (...items) => '<div class="actions">' + items.join('') + '</div>';
const entry = (title, detail) => '<div class="entry"><span>' + esc(title) +
    '</span><span class="status">' + esc(detail) + '</span></div>';
const field = (label, id, value = '', multiline = false, classes = '') => '<label class="field">' +
    esc(label) + (multiline ? '<textarea id="' + id + '" class="' + classes + '">' + esc(value) + '</textarea>' :
        '<input id="' + id + '" value="' + esc(value) + '">') + '</label>';
const select = (label, id, values, current) => '<label class="field">' + esc(label) +
    '<select id="' + id + '">' + values.map(([id, name]) => '<option value="' + esc(id) + '"' +
        (id === current ? ' selected' : '') + '>' + esc(name) + '</option>').join('') + '</select></label>';
const section = (title, body) => '<section class="block"><h2>' + esc(title) + '</h2>' + body + '</section>';

let state, revision, phase = 'review', selected = 'brief', pane = '', cachedLibrary = '';
let navigation = 0, markupVersion = 0, dialog = '', documentDraft = null, submitting = false;
let creationReceipt, buildRequest;
let briefEdit;
let conversationStatus = '';
let publishedProjectSpecs = [];
let modelSettings;
const previewUrls = new Set();

async function api(url, data) {
    const res = await fetch('/api/v1/creator/' + url, {
        method: data === undefined ? 'GET' : 'POST',
        headers: {'Content-Type': 'application/json'},
        body: data === undefined ? undefined : JSON.stringify(data)
    });
    if (res.status === 401) {
        kiAuth.authenticated = false;
        showUnlock();
        throw Error('Enter your KI operator key.');
    }
    const body = await res.json();
    if (!res.ok) throw Error(body.error || 'Creator request failed');
    return body;
}

$('creator-lock').onclick = async () => {
    try { await kiAuth.lock(); location.reload(); }
    catch { error('Unable to lock this browser. Try again.'); }
};
function showUnlock() {
    $('creator-lock').hidden = true;
    $('projectTitle').textContent = '';
    navigation++;
    $('app').innerHTML = '<div class="home"><h1>Unlock Creator</h1>' +
        '<form id="unlock-form"><label class="field">KI operator key<input id="creator-key" type="password" autocomplete="off"></label>' +
        '<button class="primary" type="submit">Unlock</button><p id="error" role="alert"></p></form></div>';
}

function current() {
    return Object.values(state?.specs || {}).find(item => item.revision === selected);
}

function proposed() {
    return state?.proposals.find(item => item.id === selected && !item.saved);
}

function briefProposal() {
    return state?.brief_proposals?.find(item => selected === 'brief-draft-' + item.id);
}

function projectURL(item, view = phase) {
    return route(state.id, view, item);
}

function libraryLink(id, title, active = selected === id) {
    return '<a href="' + esc(projectURL(id)) + '"' + (active ? ' aria-current="page"' : '') +
        '>' + esc(title) + '</a>';
}

function catalogFocus(kind, target) {
    return 'catalog-' + kind + '-' + target;
}

function componentRows() {
    const rows = new Map();
    for (const release of publishedProjectSpecs) {
        rows.set(release.kind + '/' + release.id, {kind:release.kind, target:release.id, release});
    }
    for (const item of Object.values(state.specs)) {
        const key = item.kind + '/' + item.target;
        rows.set(key, {...rows.get(key), kind:item.kind, target:item.target, item});
    }
    return [...rows.values()].map(({kind, target, release, item}) => {
        const catalog = catalogFocus(kind, target);
        const focus = item && !(item.delivery && release) ? item.revision : catalog;
        return {kind, target, item, release, catalog, focus,
            title:item?.document?.name || item?.requirements?.spec?.name || release?.spec.name || target,
            active:selected === catalog || selected === item?.revision || item?.history?.includes(selected) ||
                selected === 'prototype-' + item?.revision};
    }).sort((left, right) => left.title.localeCompare(right.title));
}

function componentVersionPicker(row) {
    if (!row) return '';
    const {item, release, catalog} = row;
    const choices = [];
    if (item && (!(item.delivery && release) || selected === item.revision)) {
        choices.push([projectURL(item.revision, 'review'), 'Working spec · revision ' + (item.number || 1)]);
    }
    if (release) {
        for (const version of release.versions) {
            choices.push([projectURL(catalog, 'review') + '/' + version, 'Published v' + version]);
        }
    }
    for (const [index, id] of [...(item?.history || []).entries()].reverse()) {
        choices.push([projectURL(id, 'review'), 'Revision ' + (index + 1)]);
    }
    const currentVersion = selected === catalog ? projectURL(catalog, 'review') + '/' + catalogSelection.version :
        projectURL(selected, 'review');
    return choices.length > 1 ? select('Spec version', 'spec-version', choices, currentVersion) : '';
}

const projectFolders = new Map();

function projectFolder(name, contents, expanded = false) {
    const key = state.id + '/' + name;
    const open = projectFolders.get(key) ?? expanded;
    return '<details class="project-folder" data-project-folder="' + esc(key) + '"' + (open ? ' open' : '') +
        '><summary>' + esc(name) + '</summary><div>' + contents + '</div></details>';
}

document.addEventListener('toggle', event => {
    const folder = event.target;
    if (folder.isConnected && folder.matches?.('[data-project-folder]'))
        projectFolders.set(folder.dataset.projectFolder, folder.open);
}, true);

function library() {
    const rows = componentRows();
    const groups = ['service', 'tool', 'ios-app'].map(kind => {
        const matches = rows.filter(row => row.kind === kind);
        return matches.length ? projectFolder(kindLabel[kind],
            matches.map(row => libraryLink(row.focus, row.title, row.active)).join(''), true) : '';
    }).join('');
    const proposals = state.proposals.filter(item => !item.saved);
    const files = libraryLink('brief', 'Project brief') + libraryLink('dependencies', 'Pinned dependencies') +
        libraryLink('versions', 'Project versions', selected === 'versions' || selected.startsWith('checkpoint-')) +
        (state.repo && !state.archived && !state.solution?.draft ? actions('<a href="' +
            projectURL('new', 'review') + '">Add spec</a>') : '');
    return '<h2>Explorer</h2>' + projectFolder(state.title,
        libraryLink('project-spec', 'Overview', selected === 'project-spec' || selected.startsWith('project-revision-')) +
        groups + (proposals.length ? projectFolder('Proposals', proposals.map(item =>
            libraryLink(item.id, item.draft.spec.name || item.draft.id)).join('')) : '') +
        projectFolder('Project files', files, true), true);
}

function draftFromProposal(item) {
    const d = item.draft;
    return {
        kind: d.kind, target: d.id, name: d.spec.name || d.id,
        markdown: d.markdown || (typeof d.brief === 'string' && d.brief) ||
            '# ' + (d.spec.name || d.id) + '\n\n## Outcome\n\n' + (d.spec.purpose || ''),
        contract: Object.fromEntries(['spec','port','workflow','sample','expected','check_fixture','delivery'].filter(k => k in d).map(k => [k, d[k]])),
        criteria: d.criteria || (Array.isArray(d.spec.acceptance) ? d.spec.acceptance.map((text, i) =>
            ({id: 'AC-' + (i + 1), text, check: 'manual'})) : []),
        dependencies: d.dependencies || [], prototype: d.prototype || null, synthetic: d.synthetic === true,
        base: item.base, proposal: item.id,
    };
}

function blankDocument() {
    return {kind:'tool', target:'', name:'', markdown:'# New specification\n\n## Outcome\n\n## Example\n\n## Scope\n\n## Open questions\n',
        contract:{}, criteria:[], dependencies:[], prototype:null, synthetic:false};
}

function deliveryScope(contract) {
    const scope = contract?.delivery;
    const calendar = scope?.calendar;
    const events = calendar?.test_events || (calendar?.test_event ? [calendar.test_event] : []);
    return '<p>' + (scope?.publish === false ? 'Deliver a checked candidate.' :
        'Publish to the local KI catalog after all required checks pass.') + '</p>' +
        (events.length ? section('Calendar test writes covered by approval', '<pre>' + esc(pretty(events)) + '</pre>' +
            '<p>Bridge ' + esc(calendar.bridge?.id) + ' · v' + esc(calendar.bridge?.version) + '</p>') : '');
}

function proposalChanges(doc) {
    if (!doc.proposal || !doc.base) return '';
    const previous = Object.values(state.specs).find(item => item.revision === doc.base)?.document;
    if (!previous) return '';
    const fields = {markdown: 'Requirements', contract: 'Build contract and delivery scope', criteria: 'Acceptance criteria',
                    dependencies: 'Dependency pins', prototype: 'Prototype'};
    return Object.entries(fields).filter(([key]) => pretty(doc[key]) !== pretty(previous[key]))
        .map(([key, label]) => '<details><summary>' + esc(label) + ' changed</summary><p>Current revision</p><pre>' +
            esc(typeof previous[key] === 'string' ? previous[key] : pretty(previous[key])) +
            '</pre><p>Proposed revision</p><pre>' + esc(typeof doc[key] === 'string' ? doc[key] : pretty(doc[key])) +
            '</pre></details>').join('');
}

function editor(doc) {
    const needsContract = !doc.contract.spec || current()?.build_issue;
    const readiness = proposed()?.approval_readiness;
    const blocked = readiness && !readiness.ok;
    return '<h1>' + (doc.base ? 'Edit specification' : 'New specification') + '</h1>' +
        (doc.base || doc.proposal ? entry('Catalog ID', doc.target) :
            select('Artifact type', 'doc-kind', [['tool','Tool'],['service','Service']], doc.kind) +
            field('Catalog ID', 'doc-target', doc.target)) +
        (proposed()?.intent ? section('Requested outcome', '<p>' + esc(proposed().intent) + '</p>') : '') +
        proposalChanges(doc) +
        field('Spec name', 'doc-name', doc.name) + field('Markdown', 'doc-markdown', doc.markdown, true, 'markdown-edit') +
        '<details' + (needsContract ? ' open' : '') + '><summary>Build contract (required for tasking)</summary>' +
        field('Build contract · JSON', 'doc-contract', pretty(doc.contract), true) +
        '<small>Tools need spec, sample and expected. Services need spec and a port. You can save a requirements draft while these details are open.</small>' +
        actions(action(doc.proposal ? 'Check approval readiness' : 'Verify contract', 'check-contract')) +
        '<p id="contract-result" role="status"></p>' +
        '<label><input type="checkbox" id="doc-synthetic"' + (doc.synthetic ? ' checked' : '') +
        '> The examples are synthetic and can be committed to Git</label></details>' +
        '<details' + (doc.proposal ? ' open' : '') + '><summary>Acceptance criteria and dependencies</summary>' +
        field('Acceptance criteria · JSON', 'doc-criteria', pretty(doc.criteria), true) +
        '<small>Use IDs like AC-01. Check types are manual, fixture, lifecycle, and integration. A fixture uses the approved example. A lifecycle criterion needs a reference such as “loopback readiness”.</small>' +
        field('Published dependencies · JSON', 'doc-dependencies', pretty(doc.dependencies), true) +
        '<small>Each dependency has kind, id and version.</small>' +
        (state.catalog_dependencies?.length ? actions(action('Use project pins', 'use-project-pins')) : '') + '</details>' +
        '<details><summary>Prototype · JSON</summary>' + field('Prototype or exception', 'doc-prototype', pretty(doc.prototype), true) +
        actions(action('Start with two screens', 'prototype-example'), action('No UI prototype needed', 'prototype-exception')) +
        '<small>Link screens to acceptance IDs. Mark a headless exception with an explanation.</small></details>' +
        ((proposed()?.schema_issue || proposed()?.draft_issue) ? '<p class="error">' + esc(proposed().schema_issue || proposed().draft_issue) + '</p>' : '') +
        (doc.proposal ? '<div id="proposal-scope">' + deliveryScope(doc.contract) + '</div>' +
            '<p id="proposal-blocker" class="error" role="status"' + (blocked ? '' : ' hidden') + '>' +
            esc(blocked ? readiness.issue : '') + '</p>' +
            actions('<span id="proposal-approve"' + (blocked ? ' hidden' : '') + '>' +
                action('Approve spec and continue', 'approve-proposal', true) + '</span>',
                action('Request changes', 'request-cycle-changes'), action('Save as draft', 'save-document')) :
            actions(action('Save requirements revision', 'save-document', true), action('Cancel', 'cancel')));
}

const markdownBody = creatorSpecReader.markdownBody;

function diagrams(version) {
    return creatorSpecReader.diagrams(document, version, () => markupVersion === version, url => previewUrls.add(url));
}

function prototypeRuntime(data) {
    const $ = id => document.getElementById(id);
    function render(id) {
        const screen = data.screens[id];
        if (!screen) return;
        $('title').textContent = screen.title;
        $('body').textContent = screen.body;
        $('criteria').textContent = screen.criteria.join(' · ');
        $('controls').replaceChildren(...screen.actions.map(action => {
            const button = document.createElement('button');
            button.textContent = action.label;
            button.onclick = () => render(action.to);
            return button;
        }));
    }
    render(data.start);
}

function mountPrototype(prototype, frame = $('prototype-frame')) {
    if (!frame || !prototype?.screens) return;
    const nonce = crypto.randomUUID().replaceAll('-', '');
    const payload = JSON.stringify(prototype).replaceAll('<', '\\u003c');
    frame.srcdoc = '<!doctype html><html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="' +
        "default-src 'none'; script-src 'nonce-" + nonce + "'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'" +
        '"><style>:root{color-scheme:light dark}body{font:16px system-ui;padding:12px;color:light-dark(#263328,#eff4ec);background:light-dark(#f4f6ef,#1c2024)}p{white-space:pre-wrap}button{margin:4px;padding:6px}small{color:light-dark(#516557,#b0bcb4)}</style>' +
        '<h2 id="title"></h2><p id="body"></p><div id="controls"></div><small id="criteria"></small>' +
        '<script nonce="' + nonce + '">(' + prototypeRuntime.toString() + ')(' + payload + ');</' + 'script></html>';
}

function reviewView(item) {
    const draft = briefProposal();
    if (draft) {
        const currentDraft = !draft.saved && draft.base === state.brief.revision;
        return '<h1>Project brief draft</h1>' + markdownBody(draft.markdown) +
            (currentDraft ? actions(action('Review and save brief', 'review-brief', true)) :
                '<p class="muted">' + (draft.saved ? 'This draft was saved to the project brief.' :
                    'The project brief has changed. Request a new draft to revise it.') + '</p>') +
            '<p><a href="' + projectURL('brief', 'review') + '">Current project brief</a></p>';
    }
    if (selected === 'brief') {
        const draft = state.brief_proposals?.findLast(item => !item.saved && item.base === state.brief.revision);
        return '<h1>Project brief</h1>' + markdownBody(state.brief?.markdown || 'This project uses the legacy workspace.') +
            (draft ? '<p><a href="' + projectURL('brief-draft-' + draft.id, 'review') + '">Open pending brief draft</a></p>' : '') +
            (state.repo ? actions(action('Edit brief', 'edit-brief'), action('Set Git author', 'edit-author')) : '');
    }
    if (selected.startsWith('prototype-')) {
        const source = Object.values(state.specs).find(row => row.revision === selected.slice(10));
        if (source?.document?.prototype?.screens) return '<h1>' + esc(source.document.name) +
            ' prototype</h1><iframe id="prototype-frame" class="preview" title="Isolated UI prototype" sandbox="allow-scripts"></iframe>' +
            actions('<a href="' + projectURL(source.revision, 'review') + '">Back to specification</a>');
    }
    if (dialog === 'brief') return '';
    if (selected === 'new' || dialog === 'document' || proposed()) {
        return editor(documentDraft || (proposed() ? draftFromProposal(proposed()) : blankDocument()));
    }
    if (!item && state.historical) {
        return '<h1>Earlier revision</h1>' + markdownBody(state.historical.document?.markdown ||
            state.historical.requirements?.spec?.markdown || '');
    }
    if (!item) return '<h1>Review specs</h1><p>Select a document from the spec library.</p>';
    if (!item.document) return '<h1>' + esc(item.requirements.spec.name) + '</h1>' +
        markdownBody(item.requirements.spec.markdown) + (state.repo && !item.delivery ?
            actions(action('Open as editable revision', 'edit-legacy', true)) : '');
    const doc = item.document;
    const readiness = item.approval_readiness;
    const approvalBlocked = readiness && !readiness.ok;
    return '<small>' + esc(item.kind + ' · r' + item.number) + '</small><h1>' + esc(doc.name) + '</h1>' +
        markdownBody(doc.markdown) +
        section('Acceptance criteria', doc.criteria.map(c => entry(c.id + ' · ' + c.text, c.check)).join('') || '<p>None recorded.</p>') +
        section('Prototype', doc.prototype?.screens ? '<a href="' + projectURL('prototype-' + item.revision, 'review') + '">Open prototype</a>' :
            esc(doc.prototype?.exception || 'A prototype decision is still needed.')) +
        (approvalBlocked ? section('Approval blocked', '<p class="error">' + esc(readiness.issue) + '</p>') : '') +
        (!approvalBlocked && item.build_issue ? '<p class="muted">Complete the build contract before tasking. ' + esc(item.build_issue) + '</p>' : '') +
        (item.review ? entry('Spec approved', item.review.commit.slice(0, 10)) : '') +
        section('Delivery scope', deliveryScope(doc.contract)) +
        actions(action('Edit spec', 'edit-document'), action('Read checkout edit', 'checkout-document'),
            action('Export Markdown', 'export'),
            ...(!item.cycle_id && !item.delivery && !item.build_run && !item.build_issue && !item.approval ?
                [...(approvalBlocked ? [] : [action('Approve spec and continue', 'approve-cycle', true)]),
                    action('Request changes', 'request-cycle-changes')] : []));
}

function taskView(item) {
    const criteria = item.document?.criteria || [];
    if (dialog === 'plan') return '<h1>Edit task plan</h1>' +
        field('Task plan · JSON', 'plan-json', pretty(item.draft_tasks || item.tasks || []), true, 'markdown-edit') +
        '<p>Each task needs title, work, check, criteria and prerequisites. Use the IDs below for criteria.</p>' +
        '<ul>' + criteria.map(criterion => '<li><code>' + esc(criterion.id) + '</code> ' + esc(criterion.text) + '</li>').join('') + '</ul>' +
        actions(action('Save plan revision', 'save-plan', true), action('Cancel', 'cancel'));
    const tasks = item.tasks || [];
    return '<h1>Task plan</h1>' + (item.stale ? '<p class="error">' + esc(item.stale) + '</p>' : '') +
        (item.state === 'planning-failed' ? '<p class="error" role="alert">' + esc(item.error) + '</p>' : '') +
        (tasks.length ? '<ol>' + tasks.map(task => '<li><strong>' + esc(task.title) + '</strong><p>' +
            esc(task.work) + '</p><small>' + esc([...task.criteria || [], ...task.prerequisites || []].join(' · ')) +
            '</small><p>' + esc(task.check) + '</p></li>').join('') + '</ol>' : '<p>Draft or edit a plan for the approved specification.</p>') +
        (item.approval ? entry('Approved task plan', item.approval.commit.slice(0, 10)) : '') +
        (item.build_issue ? '<p class="error">' + esc(item.build_issue) + '</p>' +
            actions(action('Edit build contract', 'edit-document', true)) : '') +
        (item.runtime_issue ? '<p class="error" role="alert">' + esc(item.runtime_issue) + '</p>' : '') +
        (!item.cycle_id && !item.build_run && item.review && !item.build_issue ? actions(action('Draft task plan', 'task', !tasks.length),
            action('Edit plan', 'edit-plan'),
            ...(tasks.length ? [action('Approve task plan', 'approve-plan', true)] : [])) : '');
}

function qaView(item) {
    return '<h1>QA</h1>' +
        (item.stale ? '<p class="error">' + esc(item.stale) + '</p>' : '') +
        (item.runtime_issue ? '<p class="error" role="alert">' + esc(item.runtime_issue) + '</p>' : '') +
        (item.qa ? entry('Task plan review', item.qa.passed ? 'Passed' : 'Needs changes') +
            '<p>' + esc(item.qa.notes) + '</p>' : '<p>Approve a task plan before reviewing it.</p>') +
        (item.build_issue ? '<p>Build details needed: ' + esc(item.build_issue) + '</p>' +
            actions(action('Edit build contract', 'edit-document', true)) : '') +
        (!item.cycle_id && !item.build_run && item.approval && !item.build_issue ? actions(action('Run plan QA', 'qa', true)) : '') +
        section('Acceptance evidence', (item.criterion_evidence || []).map(c =>
            entry(c.id + ' · ' + c.text, c.status) + (c.reason ? '<p>' + esc(c.reason) + '</p>' : '') +
            (!item.cycle_id && c.check === 'manual' && item.state === 'delivery-review' ?
                '<details><summary>Record evidence for ' + esc(c.id) + '</summary>' +
                select('Decision', 'decision-' + c.id, [['passed','Pass'],['failed','Fail'],
                    ...(c.status === 'pending' ? [['waived','Waive']] : [])], 'passed') +
                field('Evidence or reason', 'reason-' + c.id) + actions(action('Save evidence', 'evidence/' + c.id)) +
                '</details>' : '')).join('') || '<p>Build evidence appears here after the candidate checks run.</p>');
}

function buildView(item) {
    if (dialog === 'source') return '<h1>Implementation</h1><p><code>' + esc(implementation.path) + '</code></p>' +
        field('Source or runtime configuration', 'implementation-source', implementation.source, true, 'markdown-edit') +
        actions(action('Save implementation', 'save-refinement-source', true), action('Cancel', 'cancel'));

    const diagnostic = item.diagnostic;
    const failureDetails = diagnostic ? section('Failure details',
        entry('Stage', diagnostic.stage) +
        '<p>' + esc(diagnostic.summary) + '</p>' +
        (diagnostic.line ? '<p>Line ' + esc(diagnostic.line) +
            (diagnostic.column ? ', column ' + esc(diagnostic.column) : '') + '</p>' : '') +
        '<p>' + esc(diagnostic.next_step) + '</p>' +
        '<details><summary>Diagnostic JSON</summary><pre>' + esc(pretty(diagnostic)) + '</pre>' +
        actions(action('Copy diagnostic', 'copy-diagnostic')) + '</details>' +
        (!item.refinement ? '<p><a href="/#services/opencode/project-' + esc(state.id) + '/' +
            esc(item.revision) + '" target="_blank" rel="noopener">Troubleshoot in OpenCode</a></p>' : '')) : '';
    return '<h1>Build</h1>' +
        (item.stale ? '<p class="error">' + esc(item.stale) + '</p>' : '') +
        (item.runtime_issue ? '<p class="error" role="alert">' + esc(item.runtime_issue) + '</p>' : '') +
        (item.build_issue ? '<p class="error">' + esc(item.build_issue) + '</p>' +
            actions(action('Edit build contract', 'edit-document', true)) : '') +
        (item.approval ? entry('Approved inputs', 'r' + item.number + ' · ' + item.approval.commit.slice(0, 10)) : '') +
        (item.refinement ? entry('Base release', 'v' + item.refinement.version) +
            '<p><code>' + esc(item.refinement.repo) + '</code></p>' +
            (!item.delivery && !item.cycle_id ? actions(action('Edit implementation', 'refinement-source'),
                '<a href="/#services/opencode/artifact-' + item.kind + '-' + esc(item.target) +
                '/' + state.id + '/' + item.revision +
                '" target="_blank" rel="noopener">Open in OpenCode</a>', action('Set Git author', 'edit-author')) : '') : '') +
        entry('State', item.state) + (item.error ? '<p class="error">' + esc(item.error) + '</p>' : '') +
        failureDetails +
        (!item.qa?.passed ? '<p>Passing plan QA is required before starting a build.</p>' : '') +
        (!item.cycle_id && item.state === 'build-ready' && !item.stale && !item.build_issue && !item.runtime_issue ?
            actions(action(item.refinement ? 'Check refinement' : 'Start build', 'build', true)) : '') +
        (!item.cycle_id && item.state === 'implementation-failed' && !item.runtime_issue ?
            actions(action('Retry build or checks', 'retry')) : '') +
        (!item.cycle_id && !item.refinement && item.approval && item.qa?.passed && !item.stale && !item.runtime_issue &&
            ['build-ready','implementation-failed','delivery-review'].includes(item.state) ?
            (item.repair_checkout?.approval === item.approval?.commit ?
                actions('<a href="/#services/opencode/repair-' + esc(state.id) + '/' + esc(item.revision) +
                    '" target="_blank" rel="noopener">Open staged repair in OpenCode</a>',
                    action('Import and check repair', 'import-repair', true)) :
                actions(action('Prepare repair checkout', 'open-repair'))) : '') +
        section('Candidate', (item.build_run ? '<p><a href="/#runs/' + esc(item.build_run) + '" target="_blank" rel="noopener">Implementation run</a></p>' : '') +
            (item.check_run ? '<p><a href="/#runs/' + esc(item.check_run) + '" target="_blank" rel="noopener">Example check</a></p>' : '') +
            (item.build_attempts?.length ? '<details><summary>Generation attempts</summary><pre>' +
                esc(pretty(item.build_attempts)) + '</pre></details>' : '') +
            (item.evidence || []).map(check => entry(check.check, check.passed ? 'Passed' : 'Failed')).join('') +
            (!item.cycle_id && ['delivery-review','implementation-failed'].includes(item.state) &&
                (item.check_run || item.refinement || (item.kind === 'service' && item.evidence)) ?
                actions(action('Check edited checkout source', 'check-checkout')) : '') +
            (item.state === 'delivery-review' ? actions('<a href="' + projectURL(item.revision, 'qa') + '">Review acceptance evidence</a>',
                ...(!item.cycle_id && item.criterion_evidence?.every(c => ['passed','waived'].includes(c.status)) ?
                    [action('Publish checked delivery', 'publish', true)] : [])) : '') +
            (item.delivery && item.kind === 'service' && item.refinement && !['ki','creator'].includes(item.target) ?
                actions(action('Deploy published release', 'deploy-refinement')) : '') +
            (item.delivery ? entry('Published version', 'v' + item.delivery.version + (item.delivery.commit ?
                ' · ' + item.delivery.commit.slice(0, 10) : '')) +
            '<p><a href="' + catalogURL(item.kind, item.target, item.delivery.version) + '">Open published release in KI Catalog</a></p>' : ''));
}

let catalogEntries = [], catalogProjects = [], catalogSelection, implementation;

async function loadCatalog(session, {kind, id, version, dependency} = {}) {
    const [entries, projects] = await Promise.all([api('catalog'), state ? [] : api('projects')]);
    let item = entries.find(row => row.kind === kind && row.id === id);
    version ||= state && item && state.repo !== item.repo && state.id !== item.project ? dependency : undefined;
    if (item && version && item.version !== Number(version)) {
        [item] = await api('catalog?' + new URLSearchParams({kind, id, version}));
    }
    if (session !== navigation) return;
    catalogEntries = entries;
    catalogProjects = projects;
    catalogSelection = item && {...item, readingDraft:item.kind === 'ios-app' && !version && item.stage !== 'Published'};
}

function componentPins(project) {
    const pins = new Map((project.project_components || []).map(pin => [pin.kind + '/' + pin.id, pin]));
    for (const [key, receipt] of Object.entries(project.solution?.run?.receipts || {})) {
        const [kind, id] = key.split('/');
        if (Number.isInteger(receipt.version)) pins.set(key, {kind, id, version:receipt.version});
    }
    for (const item of Object.values(project.specs)) {
        if (Number.isInteger(item.delivery?.version)) {
            pins.set(item.kind + '/' + item.target, {kind:item.kind, id:item.target, version:item.delivery.version});
        }
    }
    return [...pins.values()];
}

async function loadProjectPublications(project, entries) {
    const pins = componentPins(project);
    const own = new Set(pins.map(pin => pin.kind + '/' + pin.id));
    for (const item of Object.values(project.specs)) {
        const key = item.kind + '/' + item.target;
        if (item.refinement?.version && !own.has(key)) {
            own.add(key);
            pins.push({kind:item.kind, id:item.target, version:item.refinement.version});
        }
    }
    const references = [...pins, ...(project.catalog_dependencies || []).filter(pin => !own.has(pin.kind + '/' + pin.id))];
    if (!project.repo) return [];
    const catalog = entries || await api('catalog');
    const versions = references.flatMap(pin => {
        const item = catalog.find(row => row.kind === pin.kind && row.id === pin.id);
        return item?.versions.includes(pin.version) &&
            (own.has(pin.kind + '/' + pin.id) || item.repo === project.repo) ? [item] : [];
    });
    const known = new Set(versions.map(item => item.kind + '/' + item.id));
    return [...versions, ...catalog.filter(item => item.kind === 'ios-app' && item.project === project.id &&
        !known.has(item.kind + '/' + item.id))];
}

function artifactLink(item, href, detail) {
    return '<a class="artifact-link" href="' + href + '">' +
        '<span>' + esc(item.spec?.name || item.id) + '<small>' + esc(item.id) + '</small></span>' +
        '<span class="artifact-version">' + esc(detail) + '</span></a>';
}

function catalogBrowse(kind) {
    const groups = kind ? [kind] : Object.keys(kindLabel);
    return '<h1>KI Catalog</h1><nav class="catalog-types" aria-label="Artifact types">' +
        [['', 'All artifacts'], ...Object.entries(kindLabel)].map(([key, label]) =>
            '<a href="' + catalogURL(key) + '"' + (key === (kind || '') ? ' aria-current="page"' : '') +
            '>' + label + '</a>').join('') + '</nav>' +
        '<div class="catalog-groups">' + groups.map(group => {
            const items = catalogEntries.filter(item => item.kind === group);
            return section(kindLabel[group], items.map(item =>
                artifactLink(item, catalogURL(group, item.id), item.kind === 'ios-app' ? item.stage : 'v' + item.version)).join('') ||
                '<p class="muted">No ' + kindLabel[group].toLowerCase() + ' in the catalogue.</p>') +
                (group === 'ios-app' ? '<details><summary>Add an iOS app</summary>' +
                    field('App ID', 'ios-new-id') + field('App draft', 'ios-new-draft', pretty({
                        name:'', project:'', repo:'', xcode_project:'', scheme:'', bundle_id:'',
                        minimum_ios:'17.0', formats:[], dependencies:[], spec:'', plan:'', tasks:''
                    }), true) + action('Save new app', 'ios-new') + '</details>' : '');
        }).join('') + '</div>';
}

function iosAppView(item) {
    const draft = item.draft;
    const published = item.published;
    const readingDraft = item.readingDraft || !published;
    const appURL = version => state ? projectURL(catalogFocus(item.kind, item.id), 'review') +
        (version ? '/' + version : '') : catalogURL(item.kind, item.id, version);
    const choices = [
        ...(item.stage !== 'Published' ? [[appURL(), 'Working spec']] : []),
        ...item.versions.map(version => [appURL(version), 'Published v' + version])
    ];
    const defaultChecks = Object.fromEntries(
        ['simulator', 'device_build', 'signing', 'install', 'launch', 'upgrade'].map(key => [key, 'pending']));
    const receipt = item.receipt || {commit:null, version:'0.1.0', build:'1', xcode:'', evidence:'', checks:defaultChecks};
    const pinRows = draft.dependencies.map(pin => entry(pin.id, pin.version ? 'v' + pin.version : 'Version pending'));
    return '<nav class="breadcrumbs"><a href="' + catalogURL('ios-app') + '">iOS Apps</a></nav>' +
        '<h1>' + esc(draft.name) + '</h1><p>' + esc(item.stage) + '</p>' +
        (choices.length > 1 ? select('Spec version', 'spec-version', choices, appURL(readingDraft ? null : item.version)) : '') +
        '<div class="ki-views ios-sections">' +
        ['Requirements','Build settings','Plan and tasks','QA and release'].map((name,i)=>
            '<button data-jump="ios-'+i+'">'+name+'</button>').join('')+'</div>' +
        '<div id="ios-0">'+markdownBody(readingDraft ? draft.spec : published.spec)+'</div>' +
        (item.project ? '<p><a href="' + route(item.project, 'review', 'project-spec') + '">Open owning project</a></p>' :
            '<p>Assign an owning Creator project before approval.</p>') +
        '<div id="ios-1">'+section('Build settings', entry('Checkout', draft.repo) + entry('Xcode project', draft.xcode_project) +
            entry('Scheme', draft.scheme) + entry('Bundle ID', draft.bundle_id) +
            entry('Minimum iOS', draft.minimum_ios) + pinRows.join('')) +
        '</div><div id="ios-2">'+section('Plan and tasks', markdownBody(draft.plan) + markdownBody(draft.tasks)) +
        '</div><div id="ios-3"><h2>QA and release</h2>' +
        (readingDraft ? '<p>Working revision · '+esc(Object.entries(receipt.checks || defaultChecks)
            .filter(([,status])=>status==='pending').map(([key])=>key.replaceAll('_',' ')).join(', ') || 'No pending checks')+'</p>' : '') +
        '<details><summary>' + (published ? 'Edit or refine draft' : 'Edit draft') + '</summary>' +
        field('Draft fields', 'ios-draft', pretty(draft), true) + action('Save draft revision', 'ios-save') + '</details>' +
        (item.stage !== 'Published' ? section('Build and QA',
            (item.approval ? '<p>Approved revision <code>' + esc(item.approval) + '</code></p>' :
                action('Approve spec and tasks', 'ios-approve', true)) +
            (item.approval ? field('Recorded build and device results', 'ios-receipt', pretty(receipt), true) +
                actions(action('Save QA results', 'ios-receipt'),
                    ...(item.stage === 'Build checked' ? [action('Publish checked release', 'ios-publish', true)] : [])) : '')) : '') +
        (published && !readingDraft ? '<details><summary>Release receipt</summary><pre>' +
            esc(pretty({revision:published.revision, ...published.receipt, dependencies:published.dependencies,
                formats:published.formats})) + '</pre></details>' : '') + '</div>';
}

document.addEventListener('click', event=>{
    const jump=event.target.closest('.ios-sections button[data-jump]');
    if (!jump) return;
    const target=$(jump.dataset.jump);
    target.tabIndex=-1;
    target.focus({preventScroll:true});
    target.scrollIntoView();
});

function catalogView() {
    const item = catalogSelection;
    if (!item) return '<h1>Artifact unavailable</h1><p><a href="#/catalog">Browse KI Catalog</a></p>';
    if (item.kind === 'ios-app') return iosAppView(item);
    const latest = item.versions[0];
    const consumers = item.consumers.map(consumer => {
        if (!consumer.project) return entry(consumer.title, 'v' + consumer.version);
        return '<div class="entry"><a href="' + route(consumer.project, 'review', 'dependencies') + '">' +
            esc(consumer.title) + '</a><span class="status">v' + consumer.version + '</span></div>';
    }).join('');
    const matches = pin => pin.kind === item.kind && pin.id === item.id;
    const component = state && componentPins(state).find(matches);
    const row = state && componentRows().find(row => row.catalog === selected);
    const projectPin = component || state?.catalog_dependencies?.find(matches);
    const versionLink = version => state ? projectURL('catalog-' + item.kind + '-' + item.id) + '/' + version :
        catalogURL(item.kind, item.id, version);
    return '<nav class="breadcrumbs" aria-label="Artifact location">' +
        (state ? (row ? '<a href="' + projectURL('project-spec', 'review') + '">Project overview</a>' :
            '<a href="' + projectURL('dependencies') + '">Pinned dependencies</a>') :
            '<a href="' + catalogURL() + '">KI Catalog</a><a href="' + catalogURL(item.kind) + '">' +
            kindLabel[item.kind] + '</a>') + '</nav>' +
        '<h1>' + esc(item.spec.name || item.id) + '</h1><p class="muted">' + esc(item.id) + '</p>' +
        (projectPin ? '<p>' + (component ? 'Project component ' : 'Project pin ') + '<strong>v' + projectPin.version + '</strong>' +
            (latest > projectPin.version ? ' · <a href="' + versionLink(latest) + '">Update available · review v' +
                latest + '</a>' : '') + '</p>' : '') +
        (row ? componentVersionPicker(row) :
            item.versions.length > 1 ? select('Published version', 'catalog-version', item.versions.map(version =>
                [String(version), 'v' + version + (version === item.active ? ' · active' : '')]), String(item.version)) : '') +
        '<div class="ki-device">'+entry('Published version','v'+item.version)+entry('Active version',item.active?'v'+item.active:'Unknown')+
        '<p>'+esc(item.spec.purpose)+'</p>'+entry('Permissions',item.spec.permissions?.join(', ') || 'None declared')+
        entry('Side effects',item.spec.side_effects || 'Not specified')+'</div>'+
        '<details class="ki-device"><summary>Published spec and contracts</summary>' +
        markdownBody(item.spec.document_markdown || item.spec.markdown || item.spec.purpose || '') + '</details>' +
        '<a href="/#specs/new/' + esc(new URLSearchParams({target:item.kind + '/' + item.id, project:state?.id || 'ki'}).toString()) +
        '">Propose a change</a>' +
        '<details><summary>Release details and actions</summary><p>Owning checkout <code>' + esc(item.repo) + '</code>' +
        (item.repo_exists ? '' : ' · Created on first refinement') + '</p>' +
        (!state ? select('Creator project', 'catalog-project', [['','Choose a project'], ...catalogProjects.map(row =>
            [row.id, row.title])], sessionStorage.kiCatalogProject || '') : '') +
        actions(...(component || projectPin?.version === item.version ? [] :
            [action(projectPin ? 'Change project pin to v' + item.version : 'Use in project', 'catalog-use')]),
            action('Refine', 'catalog-refine', true),
            ...(item.kind === 'service' && !item.installer ? [action('Deploy selected version', 'catalog-deploy')] : [])) +
        section('Used by', consumers || '<p class="muted">No known consumers.</p>') + '</details>';
}

function dependenciesView() {
    const components = componentPins(state);
    const pins = (state.catalog_dependencies || []).filter(pin =>
        !components.some(item => item.kind === pin.kind && item.id === pin.id && item.version === pin.version));
    const groups = Object.keys(kindLabel).map(kind => {
        const items = pins.filter(pin => pin.kind === kind);
        if (!items.length) return '';
        return section(kindLabel[kind], items.map(pin => {
            const artifact = catalogEntries.find(item => item.kind === kind && item.id === pin.id);
            const detail = 'Pinned v' + pin.version + (artifact?.version > pin.version ? ' · Update available' : '');
            return artifactLink(artifact || pin, projectURL('catalog-' + kind + '-' + pin.id) + '/' + pin.version, detail);
        }).join(''));
    }).join('');
    const specPins = Object.values(state.specs).flatMap(item =>
        (item.document?.dependencies || []).map(pin => ({...pin, revision: item.revision,
            spec: item.document.name})));
    const references = specPins.length ? section('Referenced in project specs', specPins.map(pin =>
        '<div class="entry"><a href="' + projectURL(pin.revision, 'review') + '">' + esc(pin.spec) +
        '</a><a href="' + catalogURL(pin.kind, pin.id, pin.version) + '">' +
        esc(pin.id) + ' · v' + pin.version + '</a></div>').join('')) : '';
    return '<h1>Dependencies</h1><p><a href="' + catalogURL() + '">Browse KI Catalog</a></p>' +
        (groups || '<p class="muted">This project has no pinned catalog versions.</p>') + references;
}

function projectVersionPicker() {
    const history = [...(state.solution?.history || [])].reverse();
    const choices = [[projectURL('project-spec', 'review'), 'Current project spec'],
        ...history.map(item => [projectURL('project-revision-' + item.revision, 'review'), 'Spec revision ' + item.number]),
        ...(state.version_history || []).map(item =>
            [projectURL('checkpoint-' + item.commit, 'review'), 'Recorded project version ' + item.number])];
    return choices.length > 1 ? select('Project version', 'spec-version', choices, projectURL(selected, 'review')) : '';
}

function projectVersions() {
    const snapshot = state.project_snapshot;
    const checkpoint = state.version_checkpoint;
    const view = snapshot?.manifest || checkpoint?.manifest;
    const pins = (title, items) => items.length ? section(title, items.map(pin =>
        '<div class="entry"><a href="' + esc(catalogURL(pin.kind, pin.id, pin.version)) + '">' +
        esc(pin.id + ' · v' + pin.version) + '</a><small>' +
        esc(pin.source_commit ? 'Source ' + pin.source_commit.slice(0, 10) : '') + '</small></div>').join('')) : '';
    return '<h1>Project versions</h1>' +
        (snapshot ? projectVersionPicker() +
            '<p><a href="' + projectURL('versions', 'review') + '">All recorded versions</a></p>' : '') +
        (!snapshot && state.version_history?.length ? section('Recorded versions', state.version_history.map(item =>
            '<p><a href="' + projectURL('checkpoint-' + item.commit, 'review') + '">Project version ' +
            esc(item.number) + '</a> · <code>' + esc(item.commit.slice(0, 10)) + '</code></p>').join('')) : '') +
        (snapshot ? markdownBody(snapshot.markdown) : '') +
        (view ? pins('Components', view.components) + pins('Dependencies', view.dependencies) :
            '<p>No project versions have been recorded.</p>') +
        (!snapshot && state.project_versioning && state.repo && !state.archived && !state.job &&
            (state.solution?.written || state.project_baseline) &&
            (componentPins(state).length || state.catalog_dependencies?.length) ?
            actions(action('Record current versions', 'record-project-versions', true)) : '');
}

async function deployVersion(target, version) {
    const storylight = target === 'storylight';
    if (!confirm(storylight ? 'Deploy this revision to live Storylight? This can interrupt the audiobook service.' :
        'Deploy ' + target + ' v' + version + '? KI may restart its managed listener.')) return;
    await api('deploy', {target, version, confirm_storylight:storylight});
}

async function catalogAction(command) {
    const session = navigation;
    const item = catalogSelection;
    const project = state?.id || $('catalog-project')?.value;
    if (command === 'catalog-deploy') {
        await deployVersion(item.id, item.version);
    } else {
        if (!project) throw Error('Select a Creator project');
        const currentProject = state || await api('projects/' + project);
        const previous = currentProject.catalog_dependencies?.find(pin => pin.kind === item.kind && pin.id === item.id)?.version;
        if (command === 'catalog-use' && previous === item.version) {
            location.hash = route(project, 'review', 'dependencies');
            return;
        }
        if (command === 'catalog-use' && previous && previous !== item.version &&
                !confirm('Change this project pin from v' + previous + ' to v' + item.version +
                         '? Published workflows keep their existing pins.')) return;
        const result = await api(command, {project, kind:item.kind, target:item.id, version:item.version, previous});
        if (command === 'catalog-refine') {
            location.hash = route(project, 'review', result.revision);
            return;
        }
        if (command === 'catalog-use') {
            location.hash = route(project, 'review', 'dependencies');
            return;
        }
    }
    if (session === navigation) await navigate();
}

function changeCatalogVersion(version) {
    const {kind, id} = catalogSelection;
    location.hash = state ? projectURL('catalog-' + kind + '-' + id) + '/' + version :
        catalogURL(kind, id, version);
}

const projectStatus = {
    running: 'Working', waiting: 'Approved · waiting on prerequisites',
    complete: 'Delivered', blocked: 'Blocked', 'review-needed': 'Changes needed',
};

function calendarProjectSetup(run, calendarContract) {
    const adapter = run?.calendar_adapter;
    if (run?.status !== 'waiting' || !adapter || calendarContract) return '';
    if (adapter.state === 'failed') return actions(action('Retry adapter build', 'calendar-retry-build', true));
    if (adapter.state !== 'ready') return '';
    const catalog = '<p><a href="' + catalogURL('service', adapter.bridge, adapter.version) +
        '">View checked Calendar bridge release</a></p>';
    if (adapter.access !== 'authorized') {
        return section('Calendar setup', catalog + '<p>macOS asks for full Calendar access so the bridge can list '
            + 'writable calendars and verify event receipts. Granting access alone queues no writes.</p>' +
            (state.job ? '<p>Waiting for the macOS permission decision.</p>' :
                actions(action('Grant Calendar access on this Mac', 'calendar-authorize', true))));
    }
    const choices = (adapter.calendars || []).map(cal => [cal.id, cal.title + ' · ' + cal.source]);
    if (!choices.length) return section('Calendar setup', catalog + '<p>macOS returned no writable calendars.</p>' +
        actions(action('Refresh Calendar access', 'calendar-authorize')));
    return section('Calendar setup', catalog +
        '<p>Choose a calendar and date to preview one timed event, one all-day event and one daily event with two occurrences.</p>' +
        select('Test calendar', 'calendar-destination', [['','Choose a calendar'], ...choices], '') +
        '<label class="field">Test date<input id="calendar-date" type="date"></label>' +
        field('Time zone', 'calendar-timezone', Intl.DateTimeFormat().resolvedOptions().timeZone) +
        actions(action('Preview live test events', 'calendar-test-plan', true)));
}

function projectBlocker(run, draft, solution) {
    if (!['blocked', 'review-needed'].includes(run?.status)) return '';
    const entry = run.events.at(-1);
    const key = entry?.artifact || draft.order[run.index];
    const child = state.creation_runs?.[run.children[key]?.run];
    const failure = child?.events.at(-1);
    const stage = cycleNodes[entry?.stage || failure?.stage]?.[0];
    const reason = entry?.note || failure?.note;
    const actionHint = entry?.next_action || failure?.next_action;
    const item = state.specs[key];
    const writes = Object.values(child?.live_operations || (child?.live_operation ? {one: child.live_operation} : {}));
    const confirmed = writes.filter(write => write.status === 'confirmed').length;
    const unknown = writes.length - confirmed;
    const writeStatus = unknown ? '<p>Calendar receipts confirmed: ' + confirmed +
        '. Writes with an unresolved result: ' + unknown +
        '. Inspect the selected calendar before authorizing any replacement events.</p>' :
        confirmed ? '<p>Calendar receipts confirmed: ' + confirmed + '.</p>' : '';
    return section('What stopped the project',
        (stage ? '<p><strong>' + esc(stage) + '</strong></p>' : '') +
        (reason ? '<p class="error">' + esc(reason) + '</p>' : '') + writeStatus +
        (solution.can_retry_delivery ?
            '<p>Retry publication in Creator using the saved checks and receipts.</p>' +
            actions(action('Retry delivery', 'retry-project-delivery', true)) :
            solution.can_resume_calendar_plan ?
            '<p>Use the same approved test events. The earlier run stopped before any Calendar write.</p>' +
            actions(action('Resume approved Calendar tests', 'resume-calendar-plan', true)) :
            actionHint ? '<p>' + esc(actionHint) + '</p>' : '') +
        (item && failure?.stage ? '<p><a href="' + projectURL(item.revision,
            failure.stage === 'deliver' ? 'qa' : cycleNodes[failure.stage]?.[1] || 'review') +
            '">' + (failure.stage === 'deliver' ? 'Inspect acceptance evidence' : 'Inspect the component and checks') +
            '</a></p>' : ''));
}

function projectView() {
    const solution = state.solution || {};
    const run = solution.run;
    const latest = solution.draft;
    const previous = solution.history || [];
    const historical = selected.startsWith('project-revision-');
    const draft = historical ? previous.find(item => selected === 'project-revision-' + item.revision) : latest;
    const heading = '<h1>Project spec</h1>' + projectVersionPicker();
    if (!draft && !historical && state.project_baseline) {
        return heading + markdownBody(state.project_baseline.markdown);
    }
    if (!draft) {
        const brief = state.brief?.markdown;
        const briefHasContent = brief?.split('\n').some(line => line.trim() && !line.trimStart().startsWith('#'));
        const primary = componentRows().find(row => row.kind === 'service') || componentRows()[0];
        return heading + (briefHasContent ? markdownBody(brief) :
            primary ? '<p><a href="' + esc(projectURL(primary.focus, 'review')) + '">Read ' + esc(primary.title) + ' spec</a></p>' :
            '<p>Describe what you want to build in chat to start the project spec.</p>') +
            (!state.repo && !state.archived ? actions(action('Create project repository', 'migrate', true)) : '');
    }
    const current = run?.revision === draft.revision;
    const running = current && run.status === 'running';
    const adapter = run?.calendar_adapter;
    const status = current ? projectStatus[run.status] :
        historical ? 'Earlier revision' : solution.readiness ? 'Setup in progress' : 'Ready for review';
    const calendarContract = Object.values(draft.documents).find(doc => doc.contract.delivery?.calendar)?.contract;
    const component = key => {
        const doc = draft.documents[key];
        const saved = state.specs[key];
        const receipt = current || (!historical && key === 'service/' + adapter?.bridge) ? run?.receipts[key] : undefined;
        const deps = doc.dependencies.map(pin => esc(pin.id) + (pin.planned ? ' · built in this project' : ' · v' + esc(pin.version)));
        return '<details><summary>' + esc(doc.name) + ' · ' + esc(doc.kind) + (receipt ? ' · checked' : '') + '</summary>' +
            markdownBody(doc.markdown) +
            (deps.length ? '<p>Dependencies: ' + deps.join(', ') + '</p>' : '') +
            (doc.start ? '<p>Approval authorizes starting this generated service on loopback port ' + esc(doc.contract.port) + '.</p>' : '') +
            '<p>' + (doc.contract.delivery?.publish === false ? 'Deliver a checked candidate.' : 'Publish the checked release to KI Catalog.') + '</p>' +
            (doc.contract.delivery?.calendar ? deliveryScope(doc.contract) : '') +
            (doc.prototype?.screens ? '<iframe class="preview" data-project-prototype="' + esc(key) +
                '" title="' + esc(doc.name) + ' prototype" sandbox="allow-scripts"></iframe>' :
                '<p class="muted">' + esc(doc.prototype?.exception) + '</p>') +
            '<ul>' + doc.criteria.map(criterion => '<li>' + esc(criterion.id + ' · ' + criterion.text) + '</li>').join('') + '</ul>' +
            (receipt?.checks?.length ? section('Evidence', receipt.checks.map(check => entry(check.text, check.status)).join('')) : '') +
            (receipt?.version ? '<p><a href="' + catalogURL(doc.kind, doc.target, receipt.version) + '">Open ' +
                esc(doc.name) + ' v' + esc(receipt.version) + '</a></p>' : '') +
            (saved && !historical ? '<p><a href="' + projectURL(saved.revision, 'review') + '">Inspect component spec</a></p>' : '') +
            '</details>';
    };
    const before = historical ? null : previous.filter(item => item.number < draft.number).at(-1);
    const changes = before && draft.order.filter(key => pretty(draft.documents[key]) !== pretty(before.documents[key]));
    const changesView = before && !current ? '<details><summary>Changes since revision ' + esc(before.number) +
        '</summary>' + (changes.length ? '<p>Updated components: ' + changes.map(key => esc(draft.documents[key].name)).join(', ') + '</p>' : '') +
        (before.markdown !== draft.markdown ? '<p><a href="' + projectURL('project-revision-' + before.revision, 'review') +
            '">Read the previous requirements</a></p>' : '') + '</details>' : '';
    return heading + '<small id="project-review-revision" data-revision="' + esc(draft.revision) + '">Revision ' +
        esc(draft.number) + ' · ' + esc(status) + '</small>' +
        (historical ? '<p><a href="' + projectURL('project-spec', 'review') + '">Current project spec</a></p>' : '') +
        (!historical && !current && solution.readiness ? '<p class="error" role="alert">' + esc(solution.readiness) + '</p>' : '') +
        (!historical ? calendarProjectSetup(run, calendarContract) : '') +
        (!historical && calendarContract && !current ? deliveryScope(calendarContract) : '') +
        (!historical && !current && (!solution.readiness || (solution.reviewable_while_waiting && !adapter)) && !state.job ?
            actions(action(calendarContract ? 'Authorize live Calendar tests and continue' : 'Approve project spec',
                'approve-project', true)) : '') +
        (current && !running && !state.job ? projectBlocker(run, draft, solution) : '') +
        markdownBody(draft.markdown) + changesView +
        section('Project acceptance', (draft.acceptance || []).map(criterion => entry(
            criterion.id + ' · ' + criterion.text, current && run.status === 'complete' ? 'Passed' : 'Required'
        )).join('')) +
        Object.keys(kindLabel).map(kind => {
            const keys = draft.order.filter(key => draft.documents[key].kind === kind);
            return keys.length ? section(kindLabel[kind], keys.map(component).join('')) : '';
        }).join('');
}

function projectProgress(panel) {
    const solution = state.solution;
    const run = solution.run;
    panel.hidden = !run && state.job?.stage !== 'project-draft';
    if (panel.hidden) return;
    const draft = [solution.draft, ...solution.history || []].find(item => item?.revision === run?.revision);
    const key = draft?.order[run.index];
    const child = state.creation_runs?.[run?.children[key]?.run];
    const last = run?.events.at(-1);
    const childEvent = child?.events.at(-1);
    const drafting = state.job?.stage === 'project-draft';
    const summary = drafting ? (state.job.draft_validation_error ?
        'Repairing the draft · attempt ' + state.job.draft_attempt + '. ' + state.job.draft_validation_error :
        state.job.revision_reason ? 'Preparing a revised project spec for your review.' :
        'Drafting the project spec from your requirements.') :
        run.status === 'running' ? childEvent?.note || last?.note :
        last?.note;
    const adapter = run?.calendar_adapter;
    const label = drafting ? 'Drafting' : run.status === 'waiting' && adapter ?
        ({ready:'Calendar bridge built', building:'Building Calendar bridge', failed:'Calendar bridge build failed'})[adapter.state] :
        projectStatus[run.status];
    const name = drafting ? '' : draft?.documents[key]?.name;
    const stage = child ? cycleNodes[run?.status === 'running' ? child.node : childEvent?.stage]?.[0] : null;
    const history = [...run?.events || [], ...Object.entries(run?.children || {}).flatMap(([key, child]) =>
        (state.creation_runs?.[child.run]?.events || []).map(event => ({...event, artifact:key})))].sort((a, b) => b.at - a.at);
    const html = '<p role="status"><strong>' + esc([label, name, stage].filter(Boolean).join(' · ')) + '</strong>' +
        (summary ? '<br>' + esc(summary) : '') + '</p>' +
        (last?.detail && last.detail !== summary ? '<p>' + esc(last.detail) + '</p>' : '') +
        (history.length ? '<details><summary>Progress history</summary><ol>' + history.map(event => '<li>' +
            esc([draft?.documents[event.artifact]?.name,
                event.from && event.from !== event.node ? (cycleNodes[event.from]?.[0] || event.from) +
                    ' → ' + (cycleNodes[event.node]?.[0] || event.node) : '',
                event.attempt ? 'Attempt ' + event.attempt : '', event.note].filter(Boolean).join(' · ')) + '</li>').join('') +
            '</ol></details>' : '');
    if (panel._rendered !== html) {
        const open = panel.querySelector('details')?.open;
        const focused = panel.contains(document.activeElement);
        panel.innerHTML = html;
        if (open && panel.querySelector('details')) panel.querySelector('details').open = true;
        if (focused) panel.querySelector('summary')?.focus();
        panel._rendered = html;
    }
}

function reader() {
    if (selected === 'project-spec' || selected.startsWith('project-revision-')) return projectView();
    if (selected === 'dependencies') return dependenciesView();
    if (selected === 'versions' || selected.startsWith('checkpoint-')) return projectVersions();
    if (selected.startsWith('catalog-')) return catalogView();
    if (!state.repo && !current() && !state.historical) return '<h1>' + esc(state.title) + '</h1><p>This project has its original catalog history. Create its project checkout to use the new review stages.</p>' +
        actions(action('Create project repository', 'migrate', true));
    if (dialog === 'author') return '<h1>Git author</h1><p>Set the author for commits in this project repository.</p>' +
        field('Author name', 'git-name') + field('Author email', 'git-email') +
        actions(action('Save project Git author', 'git-author', true), action('Cancel', 'cancel'));
    if (dialog === 'brief') return '<h1>Edit project brief</h1>' +
        field('Markdown', 'brief-markdown', briefEdit.markdown, true, 'markdown-edit') +
        actions(action('Save project brief', 'save-brief', true), action('Cancel', 'cancel'));
    const item = current();
    if (dialog === 'document') return editor(documentDraft);
    if (phase === 'review') {
        const row = componentRows().find(component => component.active);
        return (dialog || selected === 'new' ? '' : componentVersionPicker(row)) + reviewView(item);
    }
    if (!item?.document) return '<h1>' + stages[phase] + '</h1><p>Select a current specification from the library.</p>';
    return {task:taskView, qa:qaView, build:buildView}[phase](item);
}

function showReader(force = false) {
    const panel = $('reader');
    if (!panel || (!force && (dialog || selected === 'new' || proposed() || panel.contains(document.activeElement)))) return;
    const html = reader();
    if (!force && html === pane) return;
    pane = html;
    for (const url of previewUrls) URL.revokeObjectURL(url);
    previewUrls.clear();
    panel.innerHTML = '<p id="error" class="error" role="alert" hidden></p>' + html;
    diagrams(++markupVersion);
    if (selected.startsWith('prototype-')) {
        const item = Object.values(state.specs).find(row => row.revision === selected.slice(10));
        mountPrototype(item?.document?.prototype);
    } else if (state.solution && selected.startsWith('project-')) {
        const draft = selected === 'project-spec' ? state.solution.draft :
            state.solution.history?.find(item => selected === 'project-revision-' + item.revision);
        for (const frame of panel.querySelectorAll('[data-project-prototype]')) {
            mountPrototype(draft?.documents[frame.dataset.projectPrototype]?.prototype, frame);
        }
    }
}

function draftKey() { return 'creator-composer-' + state.id; }

function chatUI() {
    const node = $('transcript');
    if (!node) return;
    const inbox = $('iphone-feedback');
    const notes = state.iphone_feedback || [];
    const content = notes.map(note => '<div class="message"><strong>' +
        (note.kind === 'suggestion' ? 'Suggestion' : 'Feedback') + ' · ' + esc(note.label) + '</strong><small> · ' +
        esc(new Date(note.created * 1000).toLocaleString()) + '</small><p>' + esc(note.text) + '</p>' +
        feedbackSpec(note) + '</div>').join('');
    if (inbox._rendered !== content) {
        $('iphone-feedback-count').textContent = notes.length ? ' (' + notes.length + ')' : '';
        inbox.innerHTML = content || '<p class="muted">No feedback received.</p>';
        inbox._rendered = content;
    }
    const bottom = node.scrollHeight - node.scrollTop - node.clientHeight < 30;
    const messages = state.messages.map(message => '<div class="message"><strong>' +
        (message.role === 'user' ? 'You' : 'Creator') + '</strong><p>' + esc(message.text) + '</p>' +
        (message.project_spec ? '<a href="' + projectURL('project-spec', 'review') + '">Review project spec</a>' : '') +
        (message.brief_proposal ? '<a href="' + projectURL('brief-draft-' + message.brief_proposal, 'review') +
            '">Open brief draft</a>' : '') +
        (message.contract_proposal ? actions(action('Review build contract draft',
            'open-contract/' + message.contract_proposal.id)) : '') +
        (message.spec_proposals || []).map(id => state.proposals.find(item => item.id === id)).filter(Boolean)
            .map(item => '<p><a href="' + projectURL(item.saved || item.id, 'review') + '">' +
                'Open ' + esc(item.draft.spec.name || item.draft.id) + '</a></p>').join('') + '</div>');
    if (state.chat_progress?.reply) messages.push('<div class="message"><strong>Creator</strong><p>' +
        esc(state.chat_progress.reply) + '</p></div>');
    const value = messages.join('') || '<p class="muted">Describe what you want to build.</p>';
    if (node._rendered !== value) {
        node.innerHTML = value;
        node._rendered = value;
        if (bottom) node.scrollTop = node.scrollHeight;
    }
    const stage = state.job?.stage;
    const status = stage === 'chat' ? ({responding:'Creator is responding…', repairing:'Checking the response…'})[state.chat_progress?.phase] || 'Message queued…' :
        ({'project-draft':'Drafting the project spec…', 'project-question':'Answering your project question…', task:'Drafting tasks…', qa:'Running plan QA…', enqueue:'Queueing build…', building:'Building…',
            'tool-check':'Checking the example…', 'service-check':'Checking the service…'})[stage] || (stage ? 'Working…' : '');
    if (status !== conversationStatus) {
        $('conversation-status').textContent = status;
        conversationStatus = status;
    }
    if ($('send')) $('send').disabled = Boolean(stage || submitting || state.solution?.run?.status === 'running');
    if ($('draft-brief')) $('draft-brief').disabled = Boolean(stage || submitting);
    if ($('draft-contract')) $('draft-contract').disabled = Boolean(stage || submitting);
}

function feedbackSpec(note) {
    if (!note.revision) return '';
    const draft = state.solution?.draft;
    const earlier = state.solution?.history?.find(item => item.revision === note.revision);
    const component = Object.values(state.specs).some(item =>
        item.revision === note.revision || item.history?.includes(note.revision));
    const release = /^release-(tool|service|ios-app)-(.+)-(\d+)$/.exec(note.revision);
    const checkpoint = /^checkpoint-[0-9a-f]{40,64}$/.test(note.revision);
    const focus = checkpoint ? note.revision : draft?.revision === note.revision ? 'project-spec' :
        earlier ? 'project-revision-' + earlier.revision : component ? note.revision :
        state.brief?.revision === note.revision ? 'brief' : null;
    const text = esc(note.title + (earlier ? ' · Revision ' + earlier.number : ''));
    const link = release ? projectURL(catalogFocus(release[1], release[2]), 'review') + '/' + release[3] :
        focus ? projectURL(focus, 'review') : null;
    return '<small>' + (link ? '<a href="' + esc(link) + '" title="' +
        esc(note.revision) + '">' + text + '</a>' : text + ' · ' + esc(note.revision)) + '</small>';
}

const cycleNodes = {
    draft: ['Draft', 'review'], review: ['Spec review', 'review'], task: ['Task', 'task'],
    qa: ['Plan QA', 'qa'], build: ['Build', 'build'], checks: ['Isolated checks', 'build'],
    evidence: ['Integration & evidence', 'qa'], deliver: ['Deliver', 'build'],
};

function cycleUI() {
    const panel = $('cycle');
    if (state.solution && selected === 'project-spec') return projectProgress(panel);
    const item = current();
    const run = state.creation_runs?.[item?.cycle_id];
    const drafting = state.job?.stage === 'chat' && ['draft','refine'].includes(state.job.mode) &&
        (!state.job.revision || state.job.revision === item?.revision);
    const proposal = proposed();
    panel.hidden = !(run || drafting || proposal || (item?.document && !item.delivery && !item.approval && !item.build_run));
    if (panel.hidden) return;
    const last = run?.events.at(-1);
    const readiness = item?.approval_readiness || proposal?.approval_readiness;
    const awaitingApproval = !run || run.status === 'review-needed';
    const blocked = !drafting && awaitingApproval && readiness?.ok === false;
    const active = drafting ? 'draft' : blocked ? 'blocked' : run?.node || 'review';
    const visited = new Set(run?.events.map(event => event.node) || []);
    const blockedNode = blocked ? 'review' : active === 'blocked' ? last?.stage : undefined;
    const focus = item?.revision || selected;
    const map = Object.entries(cycleNodes).map(([node, [label, stage]]) => {
        const status = active === node ? (run?.status === 'complete' ? 'Complete' :
            run?.status === 'review-needed' ? 'Needs review' : 'Current') :
            blockedNode === node ? 'Blocked here' : visited.has(node) ? 'Visited' : 'Upcoming';
        return '<li><a data-cycle-node="' + node + '" href="' + projectURL(focus, stage) + '"' +
            (active === node ? ' aria-current="step"' : '') + '>' + esc(label) +
            '<small>' + status + '</small></a></li>';
    }).join('');
    const status = blocked ? readiness.issue : last && !drafting ? last.note : drafting ? 'Drafting and validating the spec.' :
        'Review the spec and its delivery scope.';
    const details = (run?.events || []).slice().reverse().map(event =>
        '<li><time datetime="' + new Date(event.at * 1000).toISOString() + '">' +
        esc(new Date(event.at * 1000).toLocaleTimeString()) + '</time> ' +
        esc([cycleNodes[event.from]?.[0], cycleNodes[event.node]?.[0] || event.node].filter(Boolean).join(' → ')) +
        (event.attempt ? ' · Attempt ' + event.attempt : '') + ' · ' + esc(event.note) + '</li>').join('');
    const blocker = !blocked && last?.next_action ? '<p>' + esc(last.next_action) + '</p>' : '';
    const retry = run?.status === 'blocked' && last?.stage === 'task' &&
        (!item?.plan_id || (item.state === 'task-review' && item.approval?.plan !== item.plan_id)) ?
        actions(action(item.plan_id ? 'Resume task checkpoint' : 'Retry task plan with current models', 'retry-cycle-task')) : '';
    const render = '<ol class="cycle-nodes">' + map + '</ol><p role="status">' +
        (active === 'blocked' ? '<strong>' + (run?.status === 'partial' ? 'Partial delivery' : 'Blocked') +
            '</strong> · ' : '') + esc(status) + '</p>' + blocker + retry +
        (!blocked && last?.proposed_change ? section('Proposed scope change', '<p>' + esc(last.proposed_change) + '</p>') : '') +
        (details ? '<details><summary>Run history</summary><ol>' + details + '</ol></details>' : '');
    if (panel._rendered !== render) {
        const focused = panel.contains(document.activeElement) ? document.activeElement : null;
        const focusedNode = focused?.dataset.cycleNode;
        const wasSummary = focused?.tagName === 'SUMMARY';
        const open = panel.querySelector('details')?.open;
        panel.innerHTML = render;
        if (open && panel.querySelector('details')) panel.querySelector('details').open = true;
        if (focusedNode) panel.querySelector('[data-cycle-node="' + focusedNode + '"]')?.focus();
        if (wasSummary) panel.querySelector('summary')?.focus();
        panel._rendered = render;
    }
}

function shell() {
    const projectMain = !current()?.document;
    const nav = (projectMain ? [] : Object.entries(stages)).map(([id, name]) => '<a href="' + projectURL(selected, id) + '"' +
        (id === phase ? ' aria-current="page"' : '') + '>' + name + '</a>').join('');
    const context = current()?.document?.name || 'Project conversation';
    const checkout = current()?.refinement?.repo || state.repo;
    $('projectTitle').textContent = state.title;
    $('app').classList.toggle('archived-project', Boolean(state.archived));
    $('app').innerHTML = (nav ? '<nav class="stages" aria-label="Creator stages">' + nav + '</nav>' : '') +
        '<div id="model-evidence"></div>' +
        '<div class="ki-bar project-bar"><div class="ki-views">' +
        '<button data-toggle="library" aria-pressed="true">Explorer</button>' +
        '<button data-toggle="conversation" aria-pressed="true">Conversation</button></div>' +
        (projectMain ? '<small>Select a working component spec to review its tasks, QA and build.</small>' : '') +
        '<a href="/#specs/folder/' + encodeURIComponent('/'+state.id) + '">Project specs →</a></div>' +
        (state.archived ? '<p class="archive-notice">Archived project · Read only</p>' : '') +
        '<section id="cycle" class="cycle" aria-label="Creation cycle" hidden></section>' +
        '<div class="workspace"><nav id="library" class="library" aria-label="Project specs and dependencies"></nav><article id="reader" class="reader"></article>' +
        '<section class="conversation" aria-label="Creator chat"><h2>Creator chat</h2><small>' + esc(context) + '</small>' +
        '<details><summary>iPhone feedback<span id="iphone-feedback-count"></span></summary><div id="iphone-feedback"></div></details>' +
        '<div id="transcript" class="transcript"></div><p id="conversation-status" role="status"></p>' +
        (!state.archived ? field('Message Creator', 'composer', sessionStorage.getItem(draftKey()) || '', true) +
        '<div class="actions"><button class="primary" type="button" id="send" data-action="send">Send</button>' : '') +
        (!state.solution && state.repo && (selected === 'brief' || briefProposal()) ?
            '<button type="button" id="draft-brief" data-action="draft-brief">Draft project brief</button>' : '') +
        (!state.solution && current()?.document ? '<button type="button" id="draft-contract" data-action="draft-contract">Draft build contract</button>' : '') +
        (!state.solution && current() ? action('Request refinement', 'refine') : '') +
        (!state.archived ? '</div>' : '') +
        (checkout ? '<small>' + esc(checkout) + '</small><p><a href="/#services/opencode/project-' +
            state.id + (current() ? '/' + current().revision : '') +
            '" target="_blank" rel="noopener">Open in OpenCode</a></p>' : '') + '</section></div>';
    for (const control of document.querySelectorAll('[data-toggle]')) {
        control.onclick = ()=>{
            const column=document.querySelector('.workspace .'+control.dataset.toggle);
            column.hidden=!column.hidden;
            control.setAttribute('aria-pressed',String(!column.hidden));
        };
    }
    cachedLibrary = library();
    $('library').innerHTML = cachedLibrary;
    conversationStatus = '';
    chatUI();
    cycleUI();
    showReader(true);
    showModelEvidence();
}

function showModelEvidence() {
    const output = $('model-evidence');
    if (!output || !state) return;
    const history = (state.model_history || []).filter(item => !revision || item.revision === revision);
    const observed = [...new Map(history.map(item => [item.stage, item])).values()];
    const attempts = current()?.build_attempts || [];
    const build = [...attempts].reverse().find(item => item.model);
    output.innerHTML = observed.map(item => entry(({spec:'Spec', task:'Task', qa:'QA'})[item.stage] || item.stage,
        item.model + ' · ' + item.context + ' tokens')).join('') +
        (build ? entry('Build', build.model + ' · ' + build.context_limit + ' tokens') : '');
}

async function refresh(session, force = false) {
    if (!state) return;
    const next = await api('projects/' + state.id + '?' + new URLSearchParams({revision:selected}));
    if (session !== navigation) return;
    if (next.repo !== state.repo ||
        JSON.stringify(next.catalog_dependencies) !== JSON.stringify(state.catalog_dependencies) ||
        JSON.stringify(componentPins(next)) !== JSON.stringify(componentPins(state))) {
        const publications = await loadProjectPublications(next);
        if (session !== navigation) return;
        publishedProjectSpecs = publications;
    }
    state = next;
    revision = current()?.revision;
    const tree = library();
    if (tree !== cachedLibrary) {
        $('library').innerHTML = tree;
        cachedLibrary = tree;
    }
    chatUI();
    cycleUI();
    showReader(force);
    showModelEvidence();
}

function showCompanion(settings, token) {
    const devices = settings.enrollments.map(device => {
        const expired = device.expires * 1000 <= Date.now();
        const status = device.revoked ? 'Revoked' : expired ? 'Expired' : 'Expires ' +
            new Date(device.expires * 1000).toLocaleDateString();
        return '<div class="entry"><span>' + esc(device.label) + ' · ' + (device.scope === 'creator-author' ? 'Author and approve' : 'Read and give feedback') + ' · ' + esc(status) + '</span>' +
            (!device.revoked && !expired ? action('Revoke', 'companion-revoke/' + device.id) : '') + '</div>';
    }).join('');
    $('app').innerHTML = '<div class="home"><h1>Creator on iPhone</h1><p>Connect with the Mac’s private KI address and a device token.</p>' +
        '<p id="error" class="error" role="alert" hidden></p>' +
        '<div class="ki-pair"><section class="ki-device"><h2>1 · Mac host</h2>' +
        field('Mac Tailscale hostname', 'companion-host', settings.host) + actions(action('Save hostname', 'companion-host')) +
        '</section><section class="ki-device"><h2>2 · Private route</h2>' +
        (settings.port ? '<p>Loopback port ' + esc(settings.port) + ' · Check that the private proxy forwards <code>/ki-device/v1/</code>.</p>' :
            '<p>Start KI with its device listener to enroll an iPhone.</p>') +
        '</section><section class="ki-device"><h2>3 · Creator access</h2>' +
        '<p>Read and give feedback lets a reviewer suggest changes. Author and approve also allows editing and approving spec execution.</p>' +
        '</section><section class="ki-device"><h2>4 · Enroll iPhone</h2>' +
        (settings.host && settings.port ? field('Device name', 'companion-label') +
            '<label>Device access <select id="companion-scope"><option value="creator">Read and give feedback</option>' +
            '<option value="creator-author">Author and approve spec execution</option></select></label>' +
            actions(action('Create device token', 'companion-enroll', true)) :
            '<p>Enrollment requires a saved hostname and a running device listener.</p>') +
        (token ? '<p role="status">Copy this Creator token now. It is shown once.</p><code class="device-token">' + esc(token) +
            '</code><p>On iPhone, enter <code>https://' + esc(settings.host) + '</code> and this token.</p>' : '') +
        '</section></div>' +
        (devices ? section('Enrolled devices', devices) : '') + '</div>';
}

async function navigate() {
    const session = ++navigation;
    dialog = '';
    documentDraft = null;
    briefEdit = null;
    submitting = false;
    publishedProjectSpecs = [];
    if (!kiAuth.authenticated) return showUnlock();
    $('creator-lock').hidden = false;
    const [id, view, focus, version] = path();
    const panel = window !== window.top && new URLSearchParams(location.search).get('panel') === 'specs';
    document.body.classList.toggle('spec-chat-panel', panel);
    if ((!id || id === 'studio') && !panel) {
        const query = new URLSearchParams(focus || '');
        if (view && view !== 'new') query.set('id',view);
        location.replace('/#specs/chat/' + query);
        return;
    }
    if (panel && id !== 'studio') {
        window.top.location.href = '/creator/' + location.hash;
        return;
    }
    const destinations = ['studio', 'projects', 'catalog', 'models', 'companion'];
    for (const name of destinations) $('nav-' + name).removeAttribute('aria-current');
    $('nav-' + (!id ? 'studio' : destinations.includes(id) ? id : 'projects')).setAttribute('aria-current', 'page');
    phase = stages[view] ? view : 'review';
    selected = focus || 'project-spec';
    if (!id || id === 'studio') {
        state = null;
        $('projectTitle').textContent = '';
        $('app').classList.remove('archived-project');
        const parentOptions = new URLSearchParams(window.parent.location.hash.split('/')[2] || '');
        const options = new URLSearchParams(focus || '');
        if (view && view !== 'new') options.set('id',view);
        parentOptions.delete('folder');
        parentOptions.sort();
        const sorted = new URLSearchParams(options);
        sorted.sort();
        if (parentOptions.toString() !== sorted.toString()) {
            window.parent.location.hash = 'specs/chat/' + options;
            return;
        }
        return specStudio.open(view, focus, session);
    }
    if (id === 'companion') {
        state = null;
        $('projectTitle').textContent = '';
        const settings = await api('companion');
        if (session === navigation) showCompanion(settings);
        return;
    }
    if (id === 'models') {
        state = null;
        $('projectTitle').textContent = '';
        const settings = await api('models');
        if (session !== navigation) return;
        modelSettings = settings;
        const choices = [['', 'Use active KI model'], ...settings.models.map(model => {
            const runtime = {ki:'llama.cpp',unsloth:'Unsloth',omlx:'oMLX'}[model.runtime];
            return [model.id, [model.id,runtime,model.available ? '' : 'unavailable'].filter(Boolean).join(' · ')];
        })];
        // Preserve pins that have disappeared from inventory until explicitly reassigned.
        for (const pin of Object.values(settings.assignments)) {
            if (pin?.model && !choices.some(([id])=>id===pin.model)) choices.push([pin.model, pin.model+' · unavailable']);
        }
        const stageRows = Object.entries(settings.stages).map(([key, label]) => {
            const assigned = settings.assignments[key];
            return '<div class="assignment" data-stage="'+key+'"><strong>'+esc(label)+'</strong>'+
                select('Model','creator-model-'+key,choices,assigned?.model || '')+
                field('Context tokens','creator-context-'+key,assigned?.context || 65536)+
                '<small id="assignment-'+key+'"></small></div>';
        }).join('');
        $('app').innerHTML = '<div class="home assignments"><p id="error" role="alert" hidden></p><small class="ki-kicker">Creator</small><h1>Model assignments</h1>' +
            '<p>New runs use these assignments. KI loads the stage model when it reaches the front of the inference queue.</p>' +
            (settings.active.model ? entry('Active in KI', settings.active.model +
                (settings.active.context ? ' · ' + settings.active.context + ' tokens' : '')) : '') +
            field('Filter models and runtimes', 'assignment-filter') +
            stageRows + '<p id="assignment-status" role="status"></p>' +
            actions(action('Save model assignments', 'save-creator-models', true),action('Discard changes','reset-assignments'),
                '<a href="/#models">Model inventory →</a>') +
            '<p id="model-save-status" role="status"></p></div>';
        document.querySelector('.assignments').oninput=()=>{
            $('model-save-status').textContent='';
            assignmentSummary();
        };
        assignmentSummary();
        return;
    }
    if (id === 'catalog') {
        state = null;
        $('projectTitle').textContent = '';
        const kind = Object.hasOwn(kindLabel, view) ? view : undefined;
        await loadCatalog(session, {kind, id:focus, version});
        if (session !== navigation) return;
        $('app').innerHTML = '<div class="home catalog-home"><p id="error" role="alert" hidden></p>' +
            (focus ? catalogView() : catalogBrowse(kind)) + '</div>';
        diagrams(++markupVersion);
        return;
    }
    if (id === 'projects') {
        state = null;
        $('projectTitle').textContent = '';
        const [projects, archives, location] = await Promise.all([api('projects?summary=1'), api('projects?archived=1'), api('location')]);
        if (session !== navigation) return;
        $('app').classList.remove('archived-project');
        $('app').innerHTML = '<div class="home project-home"><small class="ki-kicker">Creator</small><h1>Projects</h1>' +
            '<p id="error" class="error" role="alert" hidden></p>' +
            '<details class="ki-device"><summary>New project</summary>'+field('Project name','new-project')+
            actions(action('Create project','create',true))+'</details>' +
            '<h2>Recently updated</h2>'+(projects.map(project=>
                '<div class="project-card"><div><a href="'+route(project.id,'review','project-spec')+'">'+esc(project.title)+'</a>'+
                '<small>'+esc(new Date(project.updated*1000).toLocaleString())+'</small></div>'+
                '<span>'+esc(project.stage || [project.phase,project.last_stage].filter(Boolean).join(' · ') || 'Project workspace')+'</span>'+
                '<a href="/#specs/chat/'+esc(new URLSearchParams({project:project.id}))+'">Chat →</a></div>').join('') ||
                '<p>Create a project to start its first spec.</p>')+
            '<details class="ki-device"><summary>Project checkout settings</summary><code>'+esc(location.root)+'</code>'+
            field('Root folder for new projects','root-folder',location.root)+actions(action('Save project root','project-root'))+
            '</details>'+(archives.length ? '<details><summary>Archived projects</summary>' +
                archives.map(project => '<p><a href="' + route(project.id) + '">' + esc(project.title) + '</a></p>').join('') +
                '</details>' : '') + '</div>';
        return;
    }
    const data = await api('projects/' + id + '?' + new URLSearchParams({revision:selected}));
    if (session !== navigation) return;
    state = data;
    revision = current()?.revision;
    if (selected === 'catalog') selected = 'dependencies';
    if (selected === 'dependencies') await loadCatalog(session);
    const artifact = /^catalog-(tool|service|ios-app)-(.+)$/.exec(selected);
    if (artifact) {
        const [, kind, target] = artifact;
        const owned = componentPins(state).some(pin => pin.kind === kind && pin.id === target);
        const dependency = owned ? null : state.catalog_dependencies?.find(pin => pin.kind === kind && pin.id === target)?.version;
        await loadCatalog(session, {kind, id:target, version, dependency});
    }
    if (session !== navigation) return;
    const publications = await loadProjectPublications(data, selected === 'dependencies' || artifact ? catalogEntries : null);
    if (session !== navigation) return;
    publishedProjectSpecs = publications;
    shell();
}

function error(message) {
    let node = $('error');
    if (!node) {
        node = document.createElement('p');
        node.id = 'error';
        node.setAttribute('role', 'alert');
        $('app').prepend(node);
    }
    node.textContent = message;
    node.hidden = false;
}

function readEditor() {
    const doc = documentDraft || (proposed() ? draftFromProposal(proposed()) : blankDocument());
    return {...doc, kind:$('doc-kind')?.value || doc.kind, target:$('doc-target')?.value.trim() || doc.target,
        name:$('doc-name').value, markdown:$('doc-markdown').value,
        criteria:JSON.parse($('doc-criteria').value), contract:JSON.parse($('doc-contract').value),
        dependencies:JSON.parse($('doc-dependencies').value), prototype:JSON.parse($('doc-prototype').value),
        synthetic:$('doc-synthetic').checked};
}

function showContractResult(report) {
    const result = $('contract-result');
    result.classList.toggle('error', !report.ok);
    result.textContent = report.ok ? 'Build contract passed validation.' : report.issue;
}

function assignmentSummary() {
    const words=$('assignment-filter').value.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
    const changed=[];
    for (const [key,label] of Object.entries(modelSettings.stages)) {
        const before=modelSettings.assignments[key];
        const picker=$('creator-model-'+key);
        for (const option of picker.options) {
            const name=option.text.toLowerCase().replace(/[^a-z0-9]/g,'');
            option.hidden=Boolean(option.value && !option.selected && !words.every(word=>name.includes(word)));
        }
        const model=picker.value;
        const tokens=$('creator-context-'+key);
        tokens.disabled=!model;
        const dirty=model!==(before?.model || '') || (model && Number(tokens.value)!==before?.context);
        if (dirty) changed.push(label);
        const file=modelSettings.models.find(m=>m.id===model);
        $('assignment-'+key).innerHTML=(!model ? 'Follows KI' : file?.available ?
            '<a href="/#evaluations/'+encodeURIComponent(model)+'">Evaluations →</a>' : 'Unavailable')+
            (dirty ? ' · Changed' : '');
    }
    $('assignment-status').textContent=changed.length?'Unsaved · '+changed.join(', '):'No pending changes';
}
async function handle(command) {
    if (command==='reset-assignments') return navigate();
    if ($('error')) $('error').hidden = true;
    if (command === 'create') {
        const title = $('new-project').value;
        if (!creationReceipt || creationReceipt.title !== title) creationReceipt = {title, operation:crypto.randomUUID()};
        const result = await api('create', creationReceipt);
        creationReceipt = null;
        location.hash = '#/studio/new/' + new URLSearchParams({project:result.id});
        return;
    }
    if (command === 'project-root') {
        await api(command, {root:$('root-folder').value});
        await navigate();
        return;
    }
    if (command.startsWith('companion-')) {
        const session = navigation;
        if (command === 'companion-enroll') {
            const settings = await api('companion', {action:'enroll', label:$('companion-label').value, scope:$('companion-scope').value});
            if (session === navigation) showCompanion(settings, settings.token);
        } else {
            const settings = await api('companion', command === 'companion-host' ?
                {action:'host', host:$('companion-host').value} : {action:'revoke', id:command.split('/')[1]});
            if (session === navigation) showCompanion(settings);
        }
        return;
    }
    if (command === 'save-creator-models') {
        const assignments = {};
        for (const stage of Object.keys(modelSettings.stages)) {
            const model = $('creator-model-' + stage).value;
            if (model) assignments[stage] = {model, context:Number($('creator-context-' + stage).value)};
        }
        modelSettings = await api('models', {assignments});
        assignmentSummary();
        $('model-save-status').textContent = 'Saved for new Creator work.';
        return;
    }
    if (command.startsWith('catalog-')) return catalogAction(command);
    if (command.startsWith('ios-')) {
        const item = catalogSelection;
        if (command === 'ios-new') {
            const result = await api('ios-apps/save', {target:$('ios-new-id').value, draft:JSON.parse($('ios-new-draft').value)});
            location.hash = catalogURL('ios-app', result.id);
            return;
        }
        const operation = command.slice(4);
        const payload = {target:item.id, revision:item.revision};
        if (operation === 'save') Object.assign(payload, {base:item.versions[0], draft:JSON.parse($('ios-draft').value)});
        if (operation === 'receipt') payload.receipt = JSON.parse($('ios-receipt').value);
        if (operation === 'publish') payload.receipt_revision = item.receipt_revision;
        await api('ios-apps/' + operation, payload);
        return navigate();
    }
    const session = navigation;
    const item = current();
    const data = {project:state.id, revision};
    if (command === 'record-project-versions') {
        await api(command, data);
        await refresh(session, true);
        return;
    }
    if (['calendar-authorize','calendar-retry-build','calendar-test-plan'].includes(command)) {
        if (command === 'calendar-test-plan') Object.assign(data, {
            revision:$('project-review-revision').dataset.revision, calendar:$('calendar-destination').value,
            date:$('calendar-date').value, timezone:$('calendar-timezone').value.trim(),
        });
        await api(command, data);
        await refresh(session, true);
        return;
    }
    if (['approve-project', 'resume-calendar-plan', 'retry-project-delivery'].includes(command)) {
        await api(command, {...data, revision:$('project-review-revision')?.dataset.revision});
        await refresh(session, true);
        return;
    }
    if (command === 'request-cycle-changes') {
        const composer = $('composer');
        composer.value = (proposed() ? 'Revise this proposed spec: ' : 'Revise this spec: ');
        composer.focus();
        return;
    }
    if (command === 'copy-diagnostic') {
        await navigator.clipboard.writeText(pretty(item.diagnostic));
        return;
    } else if (command.startsWith('open-contract/')) {
        const proposal = state.messages.map(message => message.contract_proposal)
            .find(draft => draft?.id === command.split('/')[1]);
        const source = Object.values(state.specs).find(item => item.revision === proposal?.base);
        if (!source?.document) throw Error('This draft is for an earlier spec revision. Ask Creator for a new draft.');
        documentDraft = {...source.document, base:source.revision, contract:proposal.contract};
        dialog = 'document';
        showReader(true);
        $('doc-contract').closest('details').open = true;
        showContractResult(proposal);
        return;
    } else if (command === 'check-contract') {
        const input = $('doc-contract');
        const contractText = input.value;
        const doc = documentDraft || (proposed() ? draftFromProposal(proposed()) : blankDocument());
        let contract;
        try { contract = JSON.parse(contractText); }
        catch (error) { showContractResult({ok:false, issue:error.message}); return; }
        const document = {kind:$('doc-kind')?.value || doc.kind, target:$('doc-target')?.value.trim() || doc.target,
            name:$('doc-name').value, markdown:$('doc-markdown').value, contract};
        const review = proposed();
        const draft = review ? {...readEditor(), intent:review.intent} : document;
        const report = await api(review ? 'check-approval' : command, {...data, document:draft});
        if (session !== navigation || !input.isConnected || input.value !== contractText) return;
        if (review) {
            const status = $('proposal-blocker');
            status.textContent = report.issue || '';
            status.hidden = report.ok;
            $('proposal-approve').hidden = !report.ok;
            $('contract-result').textContent = report.ok ? 'Ready for spec approval.' : report.issue;
        } else {
            showContractResult(report);
        }
        return;
    } else if (command === 'edit-brief' || command === 'review-brief') {
        const draft = command === 'review-brief' ? briefProposal() : null;
        if (draft && (draft.saved || draft.base !== state.brief.revision)) throw Error('Request a new brief draft.');
        briefEdit = {markdown:draft?.markdown ?? state.brief.markdown,
            base:draft?.base ?? state.brief.revision, proposal:draft?.id};
        dialog = 'brief';
    }
    else if (command === 'edit-author') dialog = 'author';
    else if (command === 'edit-plan') dialog = 'plan';
    else if (command === 'refinement-source') {
        implementation = await api(command, data);
        if (session !== navigation) return;
        dialog = 'source';
    } else if (command === 'save-refinement-source') {
        await api(command, {...data, source:$('implementation-source').value, stamp:implementation.stamp});
        dialog = '';
        await refresh(session, true);
        return;
    } else if (command === 'deploy-refinement') {
        await deployVersion(item.target, item.delivery.version);
        await refresh(session, true);
        return;
    }
    else if (command === 'edit-document' || command === 'checkout-document') {
        documentDraft = {...item.document, base:item.revision};
        if (command === 'checkout-document') {
            const loaded = await api(command, data);
            if (session !== navigation) return;
            documentDraft = {...loaded.document, base:item.revision, file_receipt:loaded.file_receipt};
        }
        dialog = 'document';
    } else if (command === 'cancel') {
        dialog = '';
        documentDraft = null;
        if (selected === 'new' || proposed()) location.hash = projectURL('brief');
    } else if (command === 'use-project-pins') {
        const field = $('doc-dependencies');
        const deps = JSON.parse(field.value);
        const key = item => item.kind + '/' + item.id;
        field.value = pretty([...new Map([...deps, ...state.catalog_dependencies].map(item => [key(item), item])).values()]);
        return;
    } else if (command === 'prototype-example' || command === 'prototype-exception') {
        $('doc-prototype').value = pretty(command === 'prototype-exception' ?
            {exception:'This artifact has no user interface. Review the input and output example.'} :
            {start:'main', screens:{
                main:{title:'Main flow',body:'Describe the main state.',criteria:['AC-01'],actions:[{label:'Show empty state',to:'empty'}]},
                empty:{title:'Empty state',body:'Describe the alternate state.',criteria:['AC-01'],actions:[{label:'Back',to:'main'}]}
            }});
        return;
    } else if (command === 'export') {
        const url = URL.createObjectURL(new Blob([item.document.markdown], {type:'text/markdown'}));
        const link = document.createElement('a');
        link.href = url;
        link.download = item.target + '.md';
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        return;
    } else if (['send', 'refine', 'draft-brief', 'draft-contract'].includes(command)) {
        const box = $('composer');
        const text = box.value.trim() || ({
            'draft-brief':'Draft the project brief from our conversation.',
            'draft-contract':'Draft the build contract for the current spec using a synthetic example.'
        })[command];
        if (!text) return;
        const bubble = document.createElement('div');
        bubble.className = 'message';
        bubble.textContent = text;
        $('transcript').append(bubble);
        $('transcript').scrollTop = $('transcript').scrollHeight;
        try {
            const mode = {'draft-brief':'brief', 'draft-contract':'contract', refine:'refine'}[command] ||
                (text.startsWith('Revise this spec: ') && item ? 'refine' : item ? 'discuss' : 'draft');
            const reviewed = $('project-review-revision')?.dataset.revision;
            await api(state.solution && command === 'send' ? 'project-intake' : 'chat',
                {...data, text, mode, reviewed_revision:reviewed});
            if (box.value.trim() === text) {
                box.value = '';
                sessionStorage.removeItem('creator-composer-' + data.project);
            }
        } catch (err) {
            bubble.remove();
            throw err;
        }
        await refresh(session);
        return;
    } else {
        if (['save-document','approve-proposal'].includes(command)) Object.assign(data, readEditor());
        if (command === 'save-brief') Object.assign(data, {...briefEdit, markdown:$('brief-markdown').value});
        if (command === 'git-author') Object.assign(data, {name:$('git-name').value, email:$('git-email').value});
        if (command === 'save-plan') Object.assign(data, {plan:item.plan_id, tasks:JSON.parse($('plan-json').value)});
        if (command === 'approve-plan') data.plan = item.plan_id;
        if (['qa','build','retry','check-checkout','open-repair','import-repair'].includes(command)) data.approval = item.approval;
        if (command === 'build') {
            const identity = pretty([data.project, data.revision, data.approval]);
            if (buildRequest?.identity !== identity) buildRequest = {identity, operation:crypto.randomUUID()};
            data.operation = buildRequest.operation;
        }
        if (command.startsWith('evidence/')) {
            data.criterion = command.slice(9);
            data.decision = $('decision-' + data.criterion).value;
            data.reason = $('reason-' + data.criterion).value;
            data.candidate = item.checked_candidate;
            command = 'evidence';
        }
        const result = await api(command, data);
        if (session !== navigation) return;
        dialog = '';
        documentDraft = null;
        if (['save-document','edit-legacy','approve-proposal'].includes(command)) {
            location.hash = projectURL(result.revision, 'review');
            return;
        }
        if (command === 'save-brief' && selected !== 'brief') {
            location.hash = projectURL('brief', 'review');
            return;
        }
        if (command === 'migrate') return navigate();
        await refresh(session, true);
        return;
    }
    showReader(true);
}

document.addEventListener('submit', event => {
    if (event.target.id !== 'unlock-form') return;
    event.preventDefault();
    kiAuth.unlock($('creator-key').value).then(navigate).catch(err => error(err.message));
});
document.addEventListener('click', event => {
    const button = event.target.closest('[data-action]');
    if (!button || submitting) return;
    submitting = true;
    button.disabled = true;
    handle(button.dataset.action).catch(err => error(err.message)).finally(() => {
        submitting = false;
        button.disabled = false;
        if (state) chatUI();
    });
});
document.addEventListener('input', event => {
    if (event.target.id === 'composer') sessionStorage.setItem(draftKey(), event.target.value);
    if (event.target.id === 'doc-contract') $('contract-result').textContent = '';
});
document.addEventListener('keydown', event => {
    if (event.target.id === 'composer' && event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $('send').click();
    }
});
window.addEventListener('hashchange', () => navigate().then(()=>scrollTo(0,0)).catch(err => error(err.message)));
let polling = false;
setInterval(async () => {
    if (!state || !kiAuth.authenticated || ! $('reader') || document.hidden || polling || submitting) return;
    polling = true;
    try { await refresh(navigation); } catch (err) { error(err.message); } finally { polling = false; }
}, 650);
document.addEventListener('DOMContentLoaded', () => kiAuth.prepare().then(navigate).catch(err => error(err.message)));

document.addEventListener('change', event => {
    if (event.target.id === 'spec-version') location.hash = event.target.value;
    if (event.target.id === 'catalog-version') changeCatalogVersion(event.target.value);
    if (event.target.id === 'catalog-project') sessionStorage.kiCatalogProject = event.target.value;
});

document.addEventListener('input', event => {
    if (event.target.id !== 'doc-contract' || !$('proposal-scope')) return;
    try {
        $('proposal-scope').innerHTML = deliveryScope(JSON.parse(event.target.value));
    } catch {
        $('proposal-scope').textContent = 'Complete the contract JSON to review the delivery scope.';
    }
});
