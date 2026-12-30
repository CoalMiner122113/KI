'use strict';

let changeIndex;
// Kept only in this unlocked document. Include the original revision so an
// intervening save still triggers the server's optimistic concurrency check.
const unsavedSpecs = new Map();

const expandedSpecs = new Map();
let specQuery = '';

function buildSpecTree(index) {
    const root = {title:'Specs', key:'', folders:new Map(), files:[]};
    const folders = new Map([['', root]]);
    const files = new Map();
    function folder(parent, key, title) {
        if (!parent.folders.has(key)) {
            const node = {key:parent.key + '/' + key, title, parent, folders:new Map(), files:[]};
            folders.set(node.key, node);
            parent.folders.set(key, node);
        }
        return parent.folders.get(key);
    }
    const projects = new Map(index.projects.map(item => [item.id, item.title]));
    for (const [id, title] of projects) folder(root, id, title);
    const kinds = {change:'Changes', feature:'Features', project:'Project files', service:'Services',
        tool:'Tools', 'ios-app':'iOS apps', proposal:'Proposals', checkpoint:'Checkpoints'};
    for (const item of [...index.changes, ...index.library]) {
        const kind = item.kind || 'change';
        const project = folder(root, item.project, projects.get(item.project) || item.project);
        let parent = folder(project, kind, kinds[kind] || kind);
        if (item.group) parent = folder(parent, item.group, item.group_title);
        const title = item.group ? item.status : item.title;
        const file = {title, item, parent, href:'specs/' + (item.kind ? 'library/' : '') + encodeURIComponent(item.id)};
        parent.files.push(file);
        files.set(item.id, file);
    }
    return {root, folders, files};
}

function specFolderURL(node) {
    return node.parent ? 'specs/folder/' + encodeURIComponent(node.key) : 'specs';
}

function folderChildren(node) {
    return [...node.folders.values()].sort((a,b) => a.title.localeCompare(b.title, undefined, {numeric:true}));
}

function specExplorer(tree, selected) {
    const ancestors = new Set();
    for (let node = selected?.item ? selected.parent : selected; node; node = node.parent) ancestors.add(node.key);
    const query = specQuery.trim().toLowerCase();
    function branch(node, path) {
        const names = [...path, node.title];
        const children = folderChildren(node).map(child => branch(child, names)).join('') +
            node.files.map(file => {
                const match = [...names, file.title, file.item.title, file.item.path, file.item.status,
                    ...(file.item.targets || [])].join(' ').toLowerCase().includes(query);
                return match ? '<a class="sx-file" href="#' + esc(file.href) + '"' +
                    (file === selected ? ' aria-current="page"' : '') + '>' + esc(file.title) + '</a>' : '';
            }).join('');
        if (!children && query) return '';
        const open = query || ancestors.has(node.key) || expandedSpecs.get(node.key);
        return '<details data-sx-key="' + esc(node.key) + '"' + (open ? ' open' : '') +
            '><summary>' + esc(node.title) + '</summary><div class="sx-branch">' + (children || empty('No specs yet.')) + '</div></details>';
    }
    return folderChildren(tree.root).map(node => branch(node, [])).join('') ||
        empty(query ? 'No files match this search.' : 'No specs yet.');
}

function specChatURL(options) {
    return '#specs/chat/' + new URLSearchParams(options);
}

function specWorkspace(tree, selected, content, chat, revision, editing) {
    const crumbs = [];
    for (let node = selected?.item ? selected.parent : selected; node; node = node.parent)
        crumbs.unshift(link(specFolderURL(node), node.title));
    if (selected?.item) crumbs.push(esc(selected.title));
    let project = selected;
    while (project?.parent?.parent) project = project.parent;
    const owner = project?.parent ? project.key.slice(1) : '';
    const close = selected?.item ? '#' + selected.href + (revision && !selected.item.kind ? '/' + revision : '') :
        '#' + specFolderURL(selected || tree.root);
    let panel = '';
    if (chat) {
        const options = new URLSearchParams(chat);
        const id = options.get('id') || 'new';
        options.delete('id');
        options.delete('folder');
        const src = '/creator/?panel=specs#/studio/' + encodeURIComponent(id) + '/' + options;
        panel = '<section class="sx-chat" aria-label="Specs chat"><div class="sx-chat-header"><strong>Specs chat</strong>' +
            '<a href="' + esc(close) + '" aria-label="Close chat">Close</a></div><iframe title="Chat with KI" src="' + esc(src) + '"></iframe></section>';
    }
    const source = selected?.item;
    const scope = source?.kind ? {library:source.id, project:owner} :
        source ? {id:source.id, revision:revision || source.revision} : {folder:selected?.key || '', ...(owner ? {project:owner} : {})};
    const ask = !chat && !editing ? '<a href="'+esc(specChatURL(scope))+'">Ask KI</a>' : '';
    return '<div class="sx-heading"><h1>Specs</h1><div class="ki-bar">'+ask+
        '<a href="#specs/write/' +
        new URLSearchParams(owner ? {project:owner} : {}) + '">New spec</a></div></div>' +
        '<div class="sx-layout"><div class="sx-sidebar"><h2>Explorer</h2>' +
        '<input type="search" id="changeSearch" aria-label="Find specs" placeholder="Find a file…" value="' +
        esc(specQuery) + '"><div id="sx-tree" aria-label="Spec folders">' + specExplorer(tree, selected) +
        '</div></div><div class="sx-pane"><div class="sx-path">' + (crumbs.join(' / ') || link('specs','Specs')) +
        '</div><div class="sx-content">' + content + '</div></div></div>' + panel;
}

function specDirectory(node) {
    const folders = folderChildren(node).map(child => '<div class="sx-entry"><a class="sx-dir" href="#' +
        esc(specFolderURL(child)) + '">' + esc(child.title) + '</a><small>Folder</small></div>');
    const files = node.files.map(file => '<div class="sx-entry"><a class="sx-file" href="#' + esc(file.href) +
        '">' + esc(file.title) + '</a><small>' + esc(file.item.status) + '</small></div>');
    return '<h2>' + esc(node.parent ? node.title : 'Projects') + '</h2>' + ([...folders,...files].join('') || empty('No specs yet.'));
}

let activeSpecTree, selectedSpecNode;

async function changePage(id, version) {
    const chat = (id === 'chat' || (id === 'new' && new URLSearchParams(version).has('builder'))) ? new URLSearchParams(version || '') : null;
    changeIndex = await api('changes');
    if (chat?.has('reference')) {
        const doc = changeIndex.library.find(item => item.project === chat.get('project') && item.revision === chat.get('reference'));
        chat.delete('reference');
        if (doc) chat.set('library',doc.id);
        window.history.replaceState(null,'',specChatURL(chat));
    }
    if (chat) {
        id = chat.get('id') || (chat.has('library') ? 'library' : chat.has('folder') ? 'folder' : null);
        version = id === 'library' ? encodeURIComponent(chat.get('library')) :
            id === 'folder' ? encodeURIComponent(chat.get('folder')) : chat.get('revision');
    }
    const tree = buildSpecTree(changeIndex);
    const selected = id === 'folder' ? tree.folders.get(decodeURIComponent(version || '')) :
        tree.files.get(id === 'library' ? decodeURIComponent(version || '') : id) || tree.root;
    activeSpecTree = tree;
    selectedSpecNode = selected;
    const pane = content => specWorkspace(tree, selected, content, chat, version, id==='write'||id==='new');
    const close = link(specFolderURL(selected?.parent || tree.root), 'Close preview');
    if (id === 'write' || id === 'new') {
        const params = new URLSearchParams(version || '');
        const doc = params.has('change') ? await api('changes/' + encodeURIComponent(params.get('change'))) :
            params.has('library') ? await api('changes/library/' + encodeURIComponent(params.get('library'))) : null;
        const source = doc?.id?.startsWith('chg-') ? doc : null;
        const key = id+'/'+(version || '');
        const draft = unsavedSpecs.get(key);
        return pane(specEditor(changeIndex.projects, source, draft || doc, params.get('project'), key, draft));
    }
    if (id === 'library') {
        const doc = await api('changes/library/' + encodeURIComponent(decodeURIComponent(version)));
        return pane('<h2>' + esc(doc.title) + '</h2><small>' + esc(doc.path || doc.status) +
            '</small><p>' + link('specs/write/' + new URLSearchParams({library:doc.id}), 'Draft from this spec') +
            ' · ' + specDownload(doc) + ' · ' + close + '</p>' + creatorSpecReader.markdownBody(doc.markdown));
    }
    if (!id || id === 'folder') return pane(selected ? specDirectory(selected) : empty('Folder unavailable.'));
    const record = await api('changes/' + encodeURIComponent(id) + (version ? '?revision=' + encodeURIComponent(version) : ''));
    const previous = (record.history || []).filter(h=>h.revision < record.revision);
    const compare = previous.length ? '<details class="ki-device" id="comparison"><summary>Compare revisions</summary>' +
        '<label>Compare revision '+esc(record.revision)+' with<select id="compare-with">'+previous.map(h=>
            '<option value="'+esc(h.revision)+'">Revision '+esc(h.revision)+'</option>').join('')+
        '</select></label><button data-compare="'+esc(record.id)+'" data-revision="'+esc(record.revision)+'">Compare</button>'+
        '<div id="comparison-text" role="status"></div></details>' : '';
    const history = (record.history || []).map(h => link('specs/' + id + '/' + h.revision, 'Revision ' + h.revision)).join(' · ');
    const list = (title, values) => values?.length ? sec(title, '<ul>' + values.map(v => '<li>' + esc(v) + '</li>').join('') + '</ul>') : '';
    return pane('<h2>' + esc(record.title) + '</h2>' + row('Revision ' + esc(record.revision), badge(record.status)) +
        '<small>' + esc(record.path) + '</small><p>' +
        (record.revision === selected?.item?.revision ? link('specs/write/' + new URLSearchParams({change:record.id}), 'Edit spec') + ' · ' : '') +
        specDownload(record) + ' · ' + close + '</p>' + compare + creatorSpecReader.markdownBody(record.markdown) +
        list('Acceptance criteria', record.criteria) + list('Decisions', record.decisions) + list('Open questions', record.questions) +
        list('Target components', record.targets) + list('Dependencies', record.dependencies.map(e => e.target + ' requires ' + e.requires)) +
        (record.approval ? row('Approved Git commit', esc(record.approval.commit)) : '') +
        (record.execution?.groups || []).map(g => sec(g.repository, row('Execution', badge(g.state)) +
            list('Checks', g.checks) + (g.reason ? '<p>' + esc(g.reason) + '</p>' : '') +
            (g.builder_run ? link('runs/' + g.builder_run, 'Build result') : '') +
            (g.release ? row('Published version', esc(g.release.version)) : ''))).join('') +
        sec('Revision history', history || 'Current revision'));
}

document.addEventListener('input', event => {
    const editor = event.target.closest('#spec-writing');
    if (editor) {
        $('draft-status').textContent='Unsaved changes';
        unsavedSpecs.set(editor.dataset.key, {project:val('spec-owner'),title:val('spec-write-title'),
            markdown:val('spec-write-body'), revision:Number(editor.dataset.revision)});
    }
    if (event.target.id === 'changeSearch') {
        specQuery = event.target.value;
        $('sx-tree').innerHTML = specExplorer(activeSpecTree, selectedSpecNode);
    }
});
document.addEventListener('toggle', event => {
    const folder = event.target;
    if (!specQuery && folder.matches?.('[data-sx-key]') && folder.isConnected)
        expandedSpecs.set(folder.dataset.sxKey, folder.open);
}, true);

function specDownload(doc) {
    const parts = [doc.markdown];
    for (const [key,title] of Object.entries({criteria:'Acceptance criteria', decisions:'Decisions',
        questions:'Open questions',targets:'Target components'})) {
        if (doc[key]?.length) parts.push('## ' + title + '\n\n' + doc[key].map(item => '- ' + item).join('\n'));
    }
    if (doc.dependencies?.length) parts.push('## Dependencies\n\n' +
        doc.dependencies.map(edge => '- ' + edge.target + ' requires ' + edge.requires).join('\n'));
    return '<button type="button" data-spec-export="' + esc(parts.join('\n\n')) + '">Download Markdown</button>';
}

function specEditor(projects, source, doc, owner, key, draft) {
    const project = doc?.project || owner || 'ki';
    const options = projects.map(p => '<option value="' + esc(p.id) + '"' +
        (p.id === project ? ' selected' : '') + '>' + esc(p.title) + '</option>').join('');
    return '<form id="spec-writing" data-key="'+esc(key)+'" data-id="' + esc(source?.id || '') + '" data-revision="' +
        esc(draft?.revision ?? source?.revision ?? 0) + '"><h2>' + (source ? 'Edit spec' : 'New spec') + '</h2>' +
        '<label>Project<select id="spec-owner"' + (source ? ' disabled' : '') + '>' + options + '</select></label>' +
        '<label>Title<input id="spec-write-title" required maxlength="200" value="' + esc(doc?.title || '') + '"></label>' +
        '<label>Requirements · Markdown<textarea id="spec-write-body" required>' + esc(doc?.markdown || '') + '</textarea></label>' +
        '<div class="actions"><button type="submit" class="primary">Save revision</button>' +
        '<button type="button" data-spec-preview>Preview</button><small id="draft-status" role="status">' +
        (draft ? 'Restored unsaved changes' : '')+'</small></div><div id="spec-write-preview"></div></form>';
}

document.addEventListener('click', event => {
    const button = event.target.closest('[data-spec-export],[data-spec-preview]');
    if (!button) return;
    if (button.hasAttribute('data-spec-export')) downloadText('spec.md', button.dataset.specExport, 'text/markdown');
    else $('spec-write-preview').innerHTML = creatorSpecReader.markdownBody(val('spec-write-body'));
});

document.addEventListener('submit', async event => {
    const form = event.target;
    if (form.id !== 'spec-writing') return;
    event.preventDefault();
    const button = form.querySelector('[type="submit"]');
    if (button.disabled) return;
    button.disabled = true;
    const body = {project:val('spec-owner'), title:val('spec-write-title'), markdown:val('spec-write-body')};
    if (form.dataset.id) Object.assign(body, {id:form.dataset.id, base_revision:Number(form.dataset.revision)});
    // Reuse the request key when retrying the same text after a lost response.
    const fingerprint = JSON.stringify(body);
    if (form.dataset.pending !== fingerprint) {
        form.dataset.pending = fingerprint;
        form.dataset.request = crypto.randomUUID();
    }
    form.inert=true;
    try {
        const saved = await api('changes/' + (body.id ? 'save' : 'create'), {...body, request_id:form.dataset.request});
        if (form.isConnected) {
            unsavedSpecs.delete(form.dataset.key);
            notice('Spec revision saved');
            location.hash = 'specs/' + encodeURIComponent(saved.id);
        }
    } catch (err) { notice(err.message); }
    finally { form.inert=false; button.disabled = false; }
});

// Compare immutable snapshots, including criteria and decisions that live outside
// the Markdown body. Limit the highlighted range to the first and last change.
function comparisonText(doc) {
    return [doc.title, doc.markdown, ...['criteria','questions','decisions','targets','dependencies'].flatMap(key =>
        doc[key]?.length ? [key,pretty(doc[key])] : [])].join('\n').split('\n');
}
document.addEventListener('click',async event=>{
    const button=event.target.closest('#comparison button[data-compare]');
    if (!button) return;
    const output=$('comparison-text'), selector=$('compare-with');
    const versions=[selector.value,button.dataset.revision];
    button.disabled=selector.disabled=true;
    try {
        const docs=await Promise.all(versions.map(v=>api('changes/'+encodeURIComponent(button.dataset.compare)+
            '?revision='+encodeURIComponent(v))));
        const [left,right]=docs.map(comparisonText);
        let start=0, end=0;
        while (start<left.length && left[start]===right[start]) start++;
        while (end<Math.min(left.length,right.length)-start && left.at(-1-end)===right.at(-1-end)) end++;
        const changed=(lines,i)=>'<div><h3>Revision '+esc(versions[i])+'</h3><pre>'+
            esc(lines.slice(start,lines.length-end).join('\n') || '—')+'</pre></div>';
        output.innerHTML=start===left.length && start===right.length ? '<p>No content changes.</p>' :
            '<p>Changed range from line '+(start+1)+'</p><div class="ki-columns">'+changed(left,0)+changed(right,1)+'</div>';
    } catch(error) { output.textContent=error.message; }
    finally { button.disabled=selector.disabled=false; }
});
document.addEventListener('change',event=>{
    if (event.target.id==='compare-with') $('comparison-text').replaceChildren();
});
