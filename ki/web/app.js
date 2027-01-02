'use strict';

function runtimeName(runtime) {
    return ({unsloth:'Unsloth',omlx:'oMLX'})[runtime] || 'llama.cpp';
}
const $ = id => document.getElementById(id),
    esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
    } [c]));
let state, generation = 0, editingWorkflow = null, workflowOwner = '', pendingWorkflowSource = null, draggingWorkflowNode = null;
const nav = {
    inference: 'Inference',
    evaluations: 'Evaluations',
    specs: 'Specs',
    creator: 'Projects',
    overview: 'Overview',
    services: 'Services',
    apps: 'Development Apps',
    tools: 'Tools',
    schedules: 'Schedules',
    runs: 'Runs',
    models: 'Models',
    about: 'About & Manual'
};
const badge = s => '<span class="badge ' + esc(s) + '">' + esc(s) + '</span>';
const link = (path, title) => '<a href="#' + esc(path) + '">' + esc(title) + '</a>';
const row = (left, right) => '<div class="row"><div>' + left + '</div><div>' + right + '</div></div>';
const sec = (name, body) => '<section><h2>' + esc(name) + '</h2>' + body + '</section>';
const empty = t => '<p class="empty">' + esc(t) + '</p>';
const btn = (title, action, primary = false) => '<button data-act="' + esc(action) + '" class="' + (primary ? 'primary' : '') + '">' + esc(title) + '</button>';
const actions = (...buttons) => '<div class="actions">' + buttons.join('') + '</div>';
const input = (title, id, value = '', area = false) => '<label>' + esc(title) + (area ? '<textarea id="' + id + '">' + esc(value) + '</textarea>' : '<input id="' + id + '" value="' + esc(value) + '">') + '</label>';
const check = (name, id, value) => '<label><input type="checkbox" id="' + id + '" ' + (value ? 'checked' : '') + '> ' + esc(name) + '</label>';
const defaultWorkflow = mode => ({version:1,mode:mode||'code',nodes:[{id:'input',type:'input',x:55,y:75,config:{}},{id:'output',type:'output',x:455,y:75,config:{}}],edges:[{from:'input',to:'output',when:'always'}]});
function specForm(prefix, spec = {}, includeSchemas = false) {
    return input('Name',prefix+'Name',spec.name||'') + input('Purpose',prefix+'Purpose',spec.purpose||'',true) +
        (includeSchemas ? input('Input contract · JSON Schema',prefix+'Inputs',pretty('inputs' in spec ? spec.inputs : {type:'object'}),true) + input('Output contract · JSON Schema',prefix+'Outputs',pretty('outputs' in spec ? spec.outputs : {}),true) : '') +
        input('Side effects',prefix+'SideEffects',spec.side_effects||'',true) +
        input('Permissions · JSON array',prefix+'Permissions',pretty(spec.permissions||[]),true) +
        '<small>Workflow grants: model:infer · tool:&lt;id&gt;:run · service:&lt;id&gt;:&lt;action&gt;</small>' +
        input('Failure modes · JSON array',prefix+'Failures',pretty(spec.failure_modes||[]),true) +
        input('Acceptance criteria · JSON array',prefix+'Acceptance',pretty(spec.acceptance||[]),true);
}
function collectSpec(prefix, inputs, outputs) {
    if($(prefix+'Inputs'))inputs=JSON.parse(val(prefix+'Inputs'));
    if($(prefix+'Outputs'))outputs=JSON.parse(val(prefix+'Outputs'));
    return {version:1,name:val(prefix+'Name').trim(),purpose:val(prefix+'Purpose').trim(),inputs,outputs,
        side_effects:val(prefix+'SideEffects').trim(),permissions:JSON.parse(val(prefix+'Permissions')),
        failure_modes:JSON.parse(val(prefix+'Failures')),acceptance:JSON.parse(val(prefix+'Acceptance'))};
}
function specMarkdown(s) {
    const list=x=>(x||[]).map(v=>'- '+v).join('\n')||'- None specified';
    return '# '+(s.name||'Untitled')+'\n\n## Purpose\n\n'+(s.purpose||'Not specified.')+'\n\n## Inputs\n\n```json\n'+pretty(s.inputs||{})+'\n```\n\n## Outputs\n\n```json\n'+pretty(s.outputs||{})+'\n```\n\n## Side effects\n\n'+(s.side_effects||'None specified.')+'\n\n## Permissions\n\n'+list(s.permissions)+'\n\n## Failure modes\n\n'+list(s.failure_modes)+'\n\n## Acceptance criteria\n\n'+list(s.acceptance);
}
function workflowEditor(graph, owner) {
    workflowOwner=owner;
    editingWorkflow=JSON.parse(JSON.stringify(graph||defaultWorkflow(owner.startsWith('service:')?'graph':'code')));
    return '<div class="wf-toolbar"><select id="wfNewType"><option value="tool">Tool</option><option value="model">Model</option><option value="service">Service</option><option value="condition">Condition</option></select>'+btn('Add node','wfAdd')+'<small>Connect output dots to input dots. Drag node headers to arrange the graph. Node JSON can reference upstream data with {"$ref":"upstream"}, {"$ref":"input.path"}, or {{input.path}}.</small></div><div class="wf-viewport"><div id="wfCanvas" class="wf-canvas"><svg id="wfEdges"></svg>'+editingWorkflow.nodes.map(wfNodeHtml).join('')+'</div></div><div id="wfEdgeList" class="wf-edge-list"></div>';
}
function wfNodeHtml(n) {
    return '<div class="wf-node type-'+esc(n.type)+'" data-wfnode="'+esc(n.id)+'" style="left:'+Number(n.x||0)+'px;top:'+Number(n.y||0)+'px"><div class="wf-title" tabindex="0" title="Move with arrow keys" data-drag="'+esc(n.id)+'"><span>'+esc(n.type)+' · '+esc(n.id)+'</span>'+(n.type==='input'?'':btn('×','wfRemove/'+esc(n.id)))+'</div><div class="wf-ports">'+(n.type==='input'?'':'<button class="wf-port" data-port="in" data-node="'+esc(n.id)+'" title="Connect input"></button>')+'<span>'+esc(n.type)+'</span>'+(n.type==='output'?'':'<button class="wf-port" data-port="out" data-node="'+esc(n.id)+'" title="Connect output"></button>')+'</div><details><summary>Node settings · JSON</summary><textarea class="wf-config" data-node="'+esc(n.id)+'">'+esc(pretty(n.config||{}))+'</textarea></details></div>';
}
function syncWorkflowDom() {
    if(!editingWorkflow)return;
    for(const n of editingWorkflow.nodes){const el=document.querySelector('.wf-config[data-node="'+CSS.escape(n.id)+'"]');if(el){try{n.config=JSON.parse(el.value)}catch{throw Error('Node '+n.id+' has invalid JSON settings')}}}
    document.querySelectorAll('[data-edge]').forEach(el=>editingWorkflow.edges[Number(el.dataset.edge)].when=el.value);
}
function drawWorkflow() {
    if(!editingWorkflow)return;
    const canvas=$('wfCanvas');if(!canvas)return;
    const nodes=new Map(editingWorkflow.nodes.map(n=>[n.id,n]));
    const svg=$('wfEdges');svg.setAttribute('width','1500');svg.setAttribute('height','900');
    svg.innerHTML=editingWorkflow.edges.map((e,i)=>{const a=nodes.get(e.from),b=nodes.get(e.to);if(!a||!b)return '';return '<path class="wf-edge" d="M '+(a.x+205)+' '+(a.y+63)+' C '+(a.x+270)+' '+(a.y+63)+', '+(b.x-65)+' '+(b.y+35)+', '+b.x+' '+(b.y+35)+'"/><text x="'+((a.x+b.x+205)/2)+'" y="'+((a.y+b.y+63)/2-5)+'">'+esc(e.when||'always')+'</text>'}).join('');
    const edgeList=$('wfEdgeList');
    if(edgeList)edgeList.innerHTML=editingWorkflow.edges.map((edge,i)=>{const branch=nodes.get(edge.from)?.type==='condition';return '<label>'+esc(edge.from)+' → '+esc(edge.to)+'<select data-edge="'+i+'"><option '+((edge.when||'always')==='always'?'selected':'')+'>always</option>'+(branch?'<option '+(edge.when==='true'?'selected':'')+'>true</option><option '+(edge.when==='false'?'selected':'')+'>false</option>':'')+'</select>'+btn('×','wfEdgeRemove/'+i)+'</label>'}).join('')||'<small>No connections yet.</small>';
}
function readWorkflow() { syncWorkflowDom(); return JSON.parse(JSON.stringify(editingWorkflow)); }
const date = v => v ? new Date(v * 1000).toLocaleString() : '—';
const pretty = x => JSON.stringify(x, null, 2);
const routeOptions = () => new URLSearchParams(location.hash.split('?')[1]);
const path = () => location.hash.slice(1).split('?')[0].split('/').filter(Boolean);
const val = id => $(id).value;
const notice = t => {
    $('notice').textContent = t;
    clearTimeout(notice.timer);
    notice.timer = setTimeout(() => $('notice').textContent = '', 6500)
};
async function api(route, data, headers = {}) {
    const r = await fetch('/api/v1/' + route, {
        method: data === undefined ? 'GET' : 'POST',
        headers: {
            'Content-Type': 'application/json',
            ...headers
        },
        body: data === undefined ? undefined : JSON.stringify(data)
    });
    const out = await r.json();
    if (r.status === 401) {
        kiAuth.authenticated = false;
        render()
    }
    if (!r.ok) throw Object.assign(Error(out.error || r.statusText), {status: r.status});
    return out;
}

function runRows(rows) {
    return rows.map(r => row(link('runs/' + r.id, r.tool) + '<br><small>' + esc(date(r.created)) + ' · ' + esc(r.v ? 'v'+r.v : 'Draft') + ' · '+runOrigin(r)+'</small>', badge(r.state))).join('') || empty('No runs yet.')
}

const serviceLabels = {
    running: 'Running', ready: 'Running', external: 'Running', stopped: 'Stopped', starting: 'Starting',
    unhealthy: 'Unhealthy', failed: 'Failed', conflict: 'Port conflict', unavailable: 'Unavailable',
    unregistered: 'Not registered'
};
const serviceOperations = new Map();

function serviceBadge(status) {
    return '<span class="badge ' + esc(status === 'external' ? 'running' : status) + '">' +
        esc(serviceLabels[status] || 'Unknown') + '</span>';
}

function serviceReason(service) {
    return service.reason ? ' <small>' + esc(service.reason) + '</small>' : '';
}

function serviceStatusItems() {
    const {service:llama, storylight, comfyui, opencode, creator, managed_services:managed = []} = state;
    return [
        {...llama, id:'llama', name:runtimeName(llama.runtime), port:18080, adapter:'llama',
            owned:llama.ownership === 'managed',
            state:llama.state === 'ready' && llama.ownership === 'reused' ? 'external' : llama.state,
            last_started:llama.last_started ?? (llama.ownership === 'managed' ? llama.started : null)},
        {...storylight, id:'storylight', name:'Storylight', port:storylight.port || 4567,
            state:storylight.state === 'ready' && !storylight.owned ? 'external' : storylight.state, adapter:'storylight'},
        {state:'unavailable', ...comfyui, id:'comfyui', name:'ComfyUI', port:comfyui?.port || 8188,
            detail:'Image Generation', adapter:'comfyui'},
        ...managed.map(item => ({...item, name:item.spec?.name || item.id,
            adapter:'managed',
            owned:item.owned ?? item.state === 'ready'})),
        {state:'unavailable', ...opencode, id:'opencode', name:'OpenCode', detail:'Agent sessions',
            adapter:'opencode', owned:opencode?.state === 'ready'},
        {state:'ready', ...creator, id:'creator', name:'Creator', detail:'Project specs and delivery'},
        {state:'ready', ...state.inventory, id:'inventory', name:'Inventory', detail:'Pantry, wardrobe and other belongings'},
        {state:'unregistered', ...state.savour, id:'savour', name:'Savour', adapter:'savour',
            detail:'Recipes and cookbooks'},
        {state:'ready', ...state.learning, id:'learning', name:'KI Learning', detail:'Courses and study',
            adapter:state.learning ? 'learning' : null}
    ];
}

function serviceTime(value, fallback) {
    if (!Number.isFinite(value) || value <= 0) return esc(fallback);
    const instant = new Date(value * 1000);
    if (Number.isNaN(instant.getTime())) return esc(fallback);
    return '<time datetime="' + instant.toISOString() + '">' + esc(date(value)) + '</time>';
}

function serviceControl(service) {
    const pending = serviceOperations.get(service.id);
    if (pending) return '<button type="button" disabled>' + (pending === 'start' ? 'Starting…' : 'Stopping…') + '</button>';
    const action = serviceAction(service);
    if (action) {
        const label = action === 'start' ? 'Start' : 'Stop';
        return '<button type="button" data-act="service-row/' + esc(service.id) + '/' + action +
            '" aria-label="' + esc(label + ' ' + service.name) + '"' +
            (action === 'start' ? ' class="primary"' : '') + '>' + label + '</button>';
    }
    const reason = !service.adapter ? 'Runs with KI' :
        service.state === 'external' || service.ownership === 'reused' ? 'Observe only' :
        service.state === 'conflict' ? 'See details' : '—';
    return '<small>' + esc(reason) + '</small>';
}

function serviceAction(service) {
    if (!service.adapter) return null;
    if (service.can_launch !== false && ['stopped','failed'].includes(service.state)) return 'start';
    if (service.owned && ['ready','unhealthy'].includes(service.state)) return 'stop';
    return null;
}

function serviceRows(services, selected) {
    return '<ul class="service-list">' + services.map(service => {
        const title = service.id === 'creator'
            ? '<a href="/creator/" target="_blank" rel="noopener">Creator</a>'
            : service.id === 'inventory' ? '<a href="/inventory/">Inventory</a>'
            : service.id === 'learning' ? '<a href="/learning/">KI Learning</a>'
            : link('services/' + service.id, service.name);
        const options = routeOptions();
        options.set('inspect',service.id);
        const inspect = selected ? '<a class="ki-inspect" href="#services?' + esc(options) +
            '" aria-label="Inspect ' + esc(service.name) + '"' +
            (selected.id === service.id ? ' aria-current="true"' : '') + '>Inspect</a>' : '';
        const detail = service.detail ? [esc(service.detail)] : [];
        if (service.id === 'learning' && service.adapter) detail.push(link('services/learning','Manage'));
        const hasAddress = !['creator', 'opencode', 'savour'].includes(service.id) &&
            Number.isInteger(service.port) && service.port > 0 && service.port <= 65535;
        if (hasAddress) {
            const address = '127.0.0.1:' + service.port;
            detail.push('<a class="service-address" href="http://' + address + '/" target="_blank" rel="noopener noreferrer" aria-label="' +
                esc('Open ' + service.name + ' at ' + address + ' in a new tab') + '">' + address + '</a>');
        }
        if (service.adapter === 'managed') detail.push('v' + esc(service.version));
        return '<li class="service-row" data-service="' + esc(service.id) + '">' +
            '<div class="service-name">' + title + inspect + '<small>' + detail.join(' · ') + '</small>' + serviceReason(service) + '</div>' +
            '<div class="ki-state">' + serviceBadge(service.state) + '<small>' + esc(ownerLabel(service)) + '</small></div>' +
            '<dl class="service-times"><div><dt>Last run</dt><dd>' + serviceTime(service.last_started, 'Not recorded') +
            '</dd></div><div><dt>Next scheduled run</dt><dd>' + serviceTime(service.next_scheduled_run, 'Not scheduled') +
            '</dd></div></dl><div class="service-control">' + serviceControl(service) + '</div></li>';
    }).join('') + '</ul>';
}

async function handleServiceRow(id, action) {
    const service = serviceStatusItems().find(item => item.id === id);
    if (!service || serviceAction(service) !== action || serviceOperations.has(id)) return;
    if (action === 'stop' && !confirm('Stop ' + service.name + '?')) return;
    const routes = {llama:'service/', storylight:'storylight/', comfyui:'comfyui/', opencode:'chat/',
        learning:'learning-lifecycle/', savour:'savour-lifecycle/'};
    serviceOperations.set(id, action);
    document.querySelector('[data-service="' + CSS.escape(id) + '"] .service-control').innerHTML = serviceControl(service);
    try {
        if (service.adapter === 'managed') await api('services/lifecycle', {id, action});
        else await api(routes[service.adapter] + action, {});
    } catch (error) {
        notice(error.message);
    } finally {
        serviceOperations.delete(id);
        const [page, selection] = path();
        if ((!selection && (!page || page === 'overview')) || (page === 'services' && (!selection || selection === id))) await render();
    }
}

function savourPage() {
    const service = serviceStatusItems().find(item => item.id === 'savour');
    if (!service.version) {
        return sec('Set up Savour', serviceReason(service) +
            '<p>Keep your recipes on this Mac and share read-only access with your iPhone and MCP clients.</p>' +
            '<p>Follow <code>services/savour/README.md</code> to register a reviewed, committed build. Start in the KI checkout.</p>' +
            '<pre>cd services/savour\nnpm ci\nnpm run build\npython3 install.py</pre>' +
            '<p>Restart KI with its installer, then return here and select Start.</p>');
    }
    const controls = [];
    if (service.owned && service.state === 'ready') controls.push(btn('Open Savour', 'savourOpen', true));
    if (service.owned && ['ready','unhealthy'].includes(service.state)) controls.push(btn('Restart Savour', 'savourRestart'));
    if (service.loaded && ['failed','starting'].includes(service.state)) controls.push(btn('Stop Savour', 'savourStop'));
    return sec('Service status', serviceRows([service]) +
        row('Version', 'v' + esc(service.version)) +
        row('Address', '<code>127.0.0.1:' + esc(service.port) + '</code>') +
        row('Listener', esc(service.owner || '—') + ' ' + esc(service.pid || '')) +
        (controls.length ? actions(...controls) : ''));
}

const chatQuery = (project, session = '') => '?' + new URLSearchParams({project, session});
let openCodeProject = sessionStorage.kiOpenCodeProject || '';
let openCodeSession;

function setOpenCodeProject(project, creatorProject = '', creatorRevision = '') {
    openCodeSession?.close();
    openCodeProject = sessionStorage.kiOpenCodeProject = project;
    sessionStorage.kiOpenCodeCreatorProject = creatorProject;
    sessionStorage.kiOpenCodeCreatorRevision = creatorRevision;
}

function openCodeCreatorScope() {
    return {creator_project: sessionStorage.kiOpenCodeCreatorProject || '',
        creator_revision: sessionStorage.kiOpenCodeCreatorRevision || ''};
}

function openCodePickerMarkup() {
    return '<dialog class="oc-picker" id="ocPicker" aria-labelledby="ocPickerTitle">' +
        '<div class="oc-picker-head"><h2 id="ocPickerTitle">Open project</h2>' +
        '<form method="dialog"><button>Close</button></form></div>' +
        '<div class="oc-picker-body"><div class="oc-picker-projects" aria-label="Creator projects">' +
        '<h3>Creator projects</h3><div id="ocPickerProjects"></div></div>' +
        '<div class="oc-picker-browser"><div class="oc-picker-browser-head"><h3>Browse folders</h3>' +
        '<button type="button" data-act="oc/browse/%2F">Mac filesystem</button></div>' +
        '<div id="ocPickerBreadcrumbs" class="oc-picker-crumbs" role="navigation" aria-label="Folder path"></div>' +
        '<div id="ocPickerFolders" class="oc-picker-list" aria-live="polite"></div>' +
        '<div class="oc-picker-controls"><form id="ocFolder"><label for="ocProject">Go to path</label>' +
        '<input id="ocProject" placeholder="/path/to/project"><button type="submit">Go</button></form>' +
        '<button type="button" id="ocPickerOpen" class="primary" data-act="oc/choose" disabled>Open this folder</button></div>' +
        '<p id="ocPickerError" role="alert"></p></div></div></dialog>';
}

let openCodePickerRequest = 0;

async function openCodeBrowseFolder(path, focus = false) {
    const dialog = $('ocPicker');
    const request = ++openCodePickerRequest;
    const current = () => dialog.open && dialog.isConnected && request === openCodePickerRequest;
    const folders = $('ocPickerFolders');
    $('ocPickerError').textContent = '';
    $('ocPickerOpen').disabled = true;
    folders.innerHTML = empty('Loading folders…');
    try {
        const data = await api('chat/files?' + new URLSearchParams({project:path}));
        if (!current()) return;
        const pieces = path.split('/').filter(Boolean);
        const root = path.startsWith('~') ? pieces.shift() : '/';
        let directory = root;
        const trail = [[root, root]];
        for (const piece of pieces) {
            directory = directory === '/' ? '/' + piece : directory + '/' + piece;
            trail.push([piece, directory]);
        }
        $('ocPickerBreadcrumbs').innerHTML = trail.map(([label, target], index) => index === trail.length - 1 ?
            '<span aria-current="location">' + esc(label) + '</span>' :
            btn(label, 'oc/browse/' + encodeURIComponent(target))).join('<span aria-hidden="true">›</span>');
        $('ocProject').value = directory;
        $('ocPickerOpen').dataset.act = 'oc/choose/' + encodeURIComponent(directory);
        $('ocPickerOpen').disabled = false;
        folders.innerHTML = data.entries.filter(item => item.directory).map(item =>
            btn(item.name + ' ›', 'oc/browse/' + encodeURIComponent((directory === '/' ? '' : directory) + '/' + item.name))
        ).join('') || empty('No subfolders.');
        if (data.truncated) folders.insertAdjacentHTML('beforeend', '<p>Some folders may be omitted. Use Go to path to open them.</p>');
        if (focus) (folders.querySelector('button') || $('ocPickerOpen')).focus();
    } catch (error) {
        if (!current()) return;
        $('ocPickerError').textContent = error.message;
        folders.innerHTML = '';
        if (focus) $('ocProject').focus();
    }
}

async function openCodeShowPicker() {
    const dialog = $('ocPicker');
    dialog.showModal();
    const current = () => dialog.open && dialog.isConnected;
    const request = ++openCodePickerRequest;
    $('ocPickerOpen').disabled = true;
    $('ocPickerError').textContent = '';
    $('ocPickerFolders').innerHTML = empty('Loading folders…');
    $('ocPickerProjects').innerHTML = empty('Loading projects…');
    const projects = api('creator/projects').then(items => {
        if (!current()) return;
        $('ocPickerProjects').innerHTML = items.map(item =>
            btn(item.title, 'oc/choose-project/' + encodeURIComponent(item.id))).join('') ||
            empty('No Creator projects yet.');
    }).catch(error => {
        if (current()) $('ocPickerProjects').innerHTML = empty(error.message);
    });
    const location = await api('creator/location').catch(() => ({root:'/'}));
    if (current() && request === openCodePickerRequest) await openCodeBrowseFolder(openCodeProject || location.root);
    await projects;
}

async function openCodePage(session, runtime) {
    const service = runtime.opencode;
    const ready = service.state === 'ready';
    const controls = !['ready','stopped','failed'].includes(service.state) ? '' :
        btn(ready ? 'Stop server' : 'Start server', ready ? 'oc/stop' : 'oc/start', !ready);
    const top = '<div class="oc-top"><a href="#services">‹ KI Services</a><h1>OpenCode</h1><ki-appearance></ki-appearance>' +
        '<a class="oc-model" href="#inference">' + esc(runtime.model || 'Choose a model in Inference') +
        (runtime.context ? ' · ' + esc(runtime.context.toLocaleString()) + ' tokens' : '') + '</a>' +
        '<span class="oc-server">' + serviceBadge(service.state) + controls + btn('Lock', 'lock') + '</span></div>';
    const picker = ready ? openCodePickerMarkup() : '';
    if (!ready || !openCodeProject) {
        const next = ready ? 'Choose a Creator project or folder to view its sessions.' :
            service.state === 'unavailable' ? 'Check installation and access on the host, then reopen OpenCode.' :
            service.state === 'starting' ? 'Waiting for the server. Recheck when it finishes starting.' :
            'Start the server to browse projects and sessions.';
        return top + '<section class="oc-welcome ki-device"><span class="ki-kicker">Workspace setup</span>' +
            '<h2>' + (ready ? 'Open a workspace' : 'OpenCode · ' + (serviceLabels[service.state] || 'Unknown')) +
            '</h2>' + serviceReason(service) + '<p>' + next + '</p>' +
            row('Inference', runtime.model ? esc(runtime.model) : link('inference', 'Choose a model')) +
            row('Agent', 'Plan · discuss changes in Specs') +
            (ready ? btn('Choose project…', 'oc/picker', true) : btn('Recheck', 'oc/recheck')) + '</section>' + picker;
    }
    let project;
    try {
        project = await api('chat/project?' + new URLSearchParams({project: openCodeProject, ...openCodeCreatorScope()}));
    } catch (error) {
        return top + '<div class="oc-welcome"><h2>Open a workspace</h2><p role="alert">' +
            esc(error.message) + '</p>' + btn('Choose project…', 'oc/picker', true) + '</div>' + picker;
    }
    const context = project.creator_context;
    const contextLink = context?.project_id ?
        '<a class="oc-context" href="/creator/#/' + esc(context.project_id) + '/review/' +
        esc(context.revision || 'brief') + '">' + esc([context.project, context.artifact?.id].filter(Boolean).join(' · ')) +
        ' ↗</a>' : '';
    const active = project.sessions.find(item => item.id === session);
    const sessions = project.sessions.map(item =>
        '<a href="#services/opencode/' + esc(item.id) + '"' + (item.id === session ? ' aria-current="page"' : '') +
        '><span>' + esc(item.title || 'Untitled session') + '</span></a>').join('');
    const shortcuts = session ? '<div class="oc-shortcuts">' +
        '<button type="button" id="ocSessionsToggle" aria-expanded="false" aria-controls="ocWorkspace">Workspace and sessions</button>' +
        '<button type="button" id="ocJumpDraft" aria-controls="ocPrompt">Go to draft ↓</button></div>' : '';
    const sidebar = '<div id="ocWorkspace" class="oc-sidebar" role="complementary" aria-label="Workspace and sessions">' +
        '<div class="oc-workspace-label"><strong>' + esc(project.project.split('/').filter(Boolean).at(-1) || '/') +
        '</strong><small title="' + esc(project.project) + '">' + esc(project.project) + '</small>' + contextLink +
        btn('Switch project…', 'oc/picker') + '</div>' +
        '<div class="oc-panel-head"><h2>Sessions</h2>' + btn('+ New session', 'oc/create') + '</div>' +
        '<div class="oc-sessions">' + (sessions || empty('No sessions in this folder.')) + '</div></div>';
    const buildRevision = sessionStorage['kiBuildRevision:' + session];
    const skills = project.skills.map(skill =>
        '<option value="' + esc(skill.name) + '" title="' + esc(skill.description) + '">' + esc(skill.name) + '</option>').join('');
    const ask = specChatURL(context?.project_id ? {project:context.project_id,
        ...(context.revision ? {reference:context.revision} : {})} : {});
    const composer = '<form id="ocComposer" class="oc-composer" data-project="' + esc(project.project) +
        '" data-creator="' + esc(context?.project_id) + '" data-revision="' + esc(context?.revision) +
        '" data-listed="' + Boolean(active) + '">' +
        '<small class="oc-scope"><span>' + esc(project.project) +
        (context?.revision ? ' · Creator revision ' + esc(context.revision) : '') + '</span>' +
        '<button type="button" id="ocJumpRequests" aria-controls="ocRequests">Pending requests ↑</button></small>' +
        '<label class="oc-hidden-label" for="ocPrompt">Task for OpenCode</label><textarea id="ocPrompt" placeholder="What would you like to investigate?">' +
        '</textarea>' +
        '<div class="oc-composer-bar"><label>Agent <select id="ocAgent"><option value="plan">Plan</option>' +
        '</select></label><a id="ocAsk" href="' + esc(ask) + '">Ask KI to make a change</a>' +
        (skills ? '<label>Skill <select id="ocSkill"><option value="">None</option>' + skills + '</select></label>' : '') +
        '<span class="oc-composer-spacer"></span><button type="button" data-act="oc/cancel" id="ocCancel" disabled>Cancel turn</button>' +
        '<button class="primary" id="ocSend" type="submit" title="⌘ or Ctrl + Enter" disabled>Run task</button></div></form>';
    const center = '<div class="oc-center">' + (session ?
        '<div class="oc-panel-head oc-session-head"><div><h2 id="ocTitle">' + esc(active?.title || 'Session') + '</h2>' +
        '<p id="ocStatus" role="status">Loading session…</p></div>' +
        '<button id="ocRefresh" type="button" hidden>Refresh session</button>' +
        (buildRevision ? link('serviceBuilder/spec/' + buildRevision, 'Return to service spec') : '') + '</div>' +
        '<div id="ocTranscript" class="oc-transcript" aria-label="Agent activity"></div>' +
        '<div id="ocRequests" class="oc-requests" aria-live="polite" role="region" aria-label="Pending requests" tabindex="-1"></div>' +
        '<div class="oc-outcome"><span id="ocWriteStatus" role="status"></span>' +
        '<button id="ocReview" type="button" hidden>Review complete</button></div>' + composer :
        '<div class="oc-welcome"><h2>Choose a session</h2><p>Open an existing session or start one for a new task.</p>' +
        btn('New session', 'oc/create', true) + '</div>') + '</div>';
    const tabs = [['Files', 'files'], ...(session ? [['Changes', 'diff'], ['Tasks', 'tasks']] : [])];
    const inspector = '<div class="oc-inspector" role="complementary" aria-label="Workspace inspector">' +
        '<div class="oc-inspector-tabs" aria-label="Workspace views">' + tabs.map(([name, tab]) =>
            '<button type="button" data-act="oc/' + tab + '" aria-pressed="' + (tab === (session ? 'diff' : 'files')) +
            '">' + name + '</button>').join('') + '</div>' +
        '<div class="oc-inspector-content" id="ocInspector" aria-busy="true"></div></div>';
    return top + '<div class="oc-layout">' + shortcuts + sidebar + center + inspector + '</div>' + picker;
}

let openCodeTab, openCodeTasks, openCodeLocation, openCodeInspectRequest = 0;

function renderOpenCodeTasks() {
    if (openCodeTab !== 'tasks') return;
    $('ocInspector').innerHTML = openCodeTasks?.length ? '<ul class="oc-tasks">' +
        openCodeTasks.map(item => '<li><span>' + esc(String(item.status || 'pending').replaceAll('_', ' ')) +
            '</span>' + esc(item.content) + '</li>').join('') + '</ul>' : empty('The agent has not recorded tasks.');
}

async function openCodeInspect(tab, session, target = '') {
    if (!$('ocInspector')) return;
    const seq = generation, request = ++openCodeInspectRequest;
    openCodeTab = tab === 'file' ? 'files' : tab;
    document.querySelectorAll('.oc-inspector-tabs button').forEach(button =>
        button.setAttribute('aria-pressed', String(button.dataset.act === 'oc/' + openCodeTab)));
    const panel = $('ocInspector');
    const current = () => seq === generation && request === openCodeInspectRequest;
    panel.setAttribute('aria-busy', 'true');
    panel.innerHTML = '<p class="muted">Loading…</p>';
    try {
        if (tab === 'tasks') return renderOpenCodeTasks();
        if (tab === 'diff') {
            const files = await api('chat/diff' + chatQuery(openCodeProject, session));
            if (!current()) return;
            panel.innerHTML = '<div class="oc-browser-head"><strong>' + files.length + ' changed ' +
                (files.length === 1 ? 'file' : 'files') + '</strong>' + btn('Refresh', 'oc/diff') + '</div>' +
                (files.map(file => {
                    const patch = file.patch || file.diff;
                    const contents = patch ? patch.split('\n').slice(0, 1000).map(line =>
                        '<span class="' + (line.startsWith('+') ? 'oc-add' : line.startsWith('-') ? 'oc-del' : '') +
                        '">' + esc(line) + '</span>').join('\n') : esc('Before\n' + (file.before || '').slice(0, 28000) +
                        '\n\nAfter\n' + (file.after || '').slice(0, 28000));
                    const truncated = patch ? patch.split('\n').length > 1000 :
                        (file.before || '').length > 28000 || (file.after || '').length > 28000;
                    return '<details class="oc-diff"><summary><span>' + esc(file.file) + '</span><small>+' +
                        esc(file.additions || 0) + ' / −' + esc(file.deletions || 0) + '</small></summary><pre>' +
                        contents + '</pre>' + (truncated ? '<p>Preview truncated.</p>' : '') + '</details>';
                }).join('') || empty('No changes recorded for this session.'));
            return;
        }
        const resource = await api('chat/' + tab + '?' + new URLSearchParams({project:openCodeProject, path:target}));
        if (!current()) return;
        openCodeLocation = tab === 'files' ? target : target.split('/').slice(0, -1).join('/');
        const parent = target.split('/').slice(0, -1).join('/');
        panel.innerHTML = '<div class="oc-browser-head"><strong>' + esc(target || 'Workspace') + '</strong>' +
            (target ? btn('Up', 'oc/files/' + encodeURIComponent(parent)) : '') +
            btn('Refresh', 'oc/' + tab + '/' + encodeURIComponent(target)) + '</div>' +
            (tab === 'file' ? '<pre class="oc-file-text">' + esc(resource.text) + '</pre>' :
                (resource.entries.map(entry => btn((entry.directory ? '▸  ' : '') + entry.name,
                    'oc/' + (entry.directory ? 'files' : 'file') + '/' +
                    encodeURIComponent([target, entry.name].filter(Boolean).join('/')))).join('') ||
                    empty('This folder is empty.')) +
                (resource.truncated ? '<p>Showing up to 250 entries.</p>' : ''));
    } catch (error) {
        if (current()) {
            panel.innerHTML = '<p role="alert">' + esc(error.message) + '</p>' +
                (openCodeTab === 'files' ? btn('Back to files', 'oc/files/' + encodeURIComponent(openCodeLocation || '')) : '');
        }
    } finally {
        if (current()) panel.setAttribute('aria-busy', 'false');
    }
}

function chatPart(part) {
    if (part.type === 'text' && !part.ignored && !part.synthetic) return '<div class="oc-text">' + esc(part.text) + '</div>';
    if (part.type === 'tool') {
        const tool = part.state || {};
        const subject = tool.title || tool.input?.filePath || tool.input?.command || tool.input?.pattern || '';
        return '<details class="oc-tool" data-part="' + esc(part.id) + '"><summary><code>' + esc(part.tool) +
            '</code><span>' + esc(subject) + '</span><small>' + esc(tool.status) + '</small></summary>' +
            '<pre>' + esc(pretty(tool.input || {})) + '</pre>' +
            (tool.output || tool.error ? '<pre>' + esc(tool.output || tool.error) + '</pre>' : '') + '</details>';
    }
    if (part.type === 'file') return '<div>' + esc(part.filename || part.mime) + '</div>';
    return '';
}

function chatQuestions(item) {
    const questions = item.questions.map((question, index) => {
        const options = question.options.map(option => '<label><input type="' +
            (question.multiple ? 'checkbox' : 'radio') + '" name="oc-' + esc(item.id) + '-' + index +
            '" value="' + esc(option.label) + '"> ' + esc(option.label) +
            (option.description ? ' <small>' + esc(option.description) + '</small>' : '') + '</label>').join('');
        return '<fieldset data-chat-question><legend>' + esc(question.question) + '</legend>' + options +
            (question.custom === false ? '' : '<label>Other answer<input data-custom></label>') + '</fieldset>';
    }).join('');
    return '<div class="oc-request" data-question="' + esc(item.id) + '">' + questions +
        actions(btn('Send answers', 'oc/question/' + item.id, true), btn('Dismiss', 'oc/rejectQuestion/' + item.id)) + '</div>';
}

// Keep decisions pending across Back and re-entry to the same workspace. Only
// action metadata lives here. The editable draft stays in this tab's session.
const openCodeWrites = new Map();
let snapshotSequence = 0;

function actionKey(action, request) {
    if (action === 'question' || action === 'rejectQuestion') return 'question/' + request;
    return action === 'permission' ? 'permission/' + request : action;
}

function sessionControls(view) {
    const writes = view.writes;
    $('ocSend').disabled = !view.fresh || view.busy || writes.has('prompt');
    $('ocCancel').disabled = !view.fresh || !view.busy || writes.has('cancel');
    for (const button of $('ocRequests').querySelectorAll('button')) {
        const [, action, request] = button.dataset.act.split('/');
        button.disabled = !view.fresh || writes.has(actionKey(action, request));
    }
    const failed = [...writes.values()].filter(item => item.error);
    const review = $('ocReview');
    review.hidden = !failed.length;
    review.disabled = !view.fresh || failed.some(item => !item.checked);
    const status = $('ocWriteStatus');
    const messages = [...writes.values()].map(item => item.label + ' · ' +
        (item.error || (item.after ? 'Sent. Waiting for an update.' : 'Sending…')));
    if (failed.length) messages.push('Inspect the session before trying again. Review complete sends nothing.');
    const text = messages.join(' ');
    if (status.textContent !== text) status.textContent = text;
}

function reconcileWrites(view, serial, data) {
    // A read that started before a POST settled cannot establish its outcome.
    const present = new Set([...data.permissions.map(item => 'permission/' + item.id),
        ...data.questions.map(item => 'question/' + item.id)]);
    for (const [key, item] of view.writes) {
        if (item.after == null || serial <= item.after) continue;
        if (item.error) item.checked = true;
        else if (!present.has(key)) view.writes.delete(key);
    }
    if (!view.writes.size) openCodeWrites.delete(view.key);
}

async function sessionWrite(view, action, body) {
    const key = actionKey(action, body.request);
    if (!view.current() || !view.fresh || view.writes.has(key)) return;
    const labels = {prompt:'Task', cancel:'Cancel', permission:'Denial', question:'Answer', rejectQuestion:'Dismissal'};
    const item = {label:labels[action]};
    const draft = action === 'prompt' && sessionStorage.getItem(view.key);
    view.writes.set(key, item);
    openCodeWrites.set(view.key, view.writes);
    sessionControls(view);

    // The server may already have acted when a response is lost. Never replay.
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    try {
        const endpoint = action === 'rejectQuestion' ? 'question' : action;
        const response = await fetch('/api/v1/chat/' + endpoint, {
            method:'POST', signal:controller.signal, headers:{'Content-Type':'application/json'},
            body:JSON.stringify({project:view.project, session:view.session, ...body})
        });
        if (!response.ok) {
            const detail = await response.json().catch(() => null);
            throw Object.assign(Error(detail?.error || response.statusText), {status:response.status});
        }
        const result = await response.json();
        if (action === 'prompt') {
            if (!result?.accepted) throw Error();
            if (sessionStorage.getItem(view.key) === draft) {
                sessionStorage.removeItem(view.key);
                if (openCodeSession?.current() && openCodeSession.key === view.key && $('ocPrompt').value === body.text)
                    $('ocPrompt').value = '';
            }
        }
    } catch (error) {
        item.error = error.status >= 400 && error.status < 500 ?
            'Request rejected (HTTP ' + error.status + '). ' + error.message :
            'No confirmation. The action may have succeeded.';
        if (error.status === 401 && view.current()) {
            kiAuth.authenticated = false;
            render();
        }
    } finally {
        clearTimeout(timeout);
        item.after = snapshotSequence;
        if (openCodeSession?.current() && openCodeSession.key === view.key) sessionControls(openCodeSession);
    }
}

function sessionStatus(view, fresh, message) {
    view.fresh = fresh;
    const status = $('ocStatus');
    status.classList.toggle('oc-stale', !fresh);
    if (status.textContent !== message) status.textContent = message;
    sessionControls(view);
}

// A long read is already unsafe for decisions, even before it times out.
async function sessionSnapshot(view) {
    const read = new AbortController();
    const cancel = () => {
        clearTimeout(slow);
        clearTimeout(timeout);
        read.abort();
    };
    view.signal.addEventListener('abort', cancel, {once:true});
    const slow = setTimeout(() => {
        if (view.current()) sessionStatus(view, false, 'Session stale · Waiting for an update. Actions paused.');
    }, 3000);
    const timeout = setTimeout(cancel, 10000);
    try {
        const response = await fetch('/api/v1/chat/session' + view.query, {signal:read.signal});
        if (!response.ok) {
            response.body?.cancel().catch(() => {});
            throw Object.assign(Error('HTTP ' + response.status), {status:response.status});
        }
        return await response.json();
    } finally {
        clearTimeout(slow);
        clearTimeout(timeout);
        view.signal.removeEventListener('abort', cancel);
    }
}

function refreshOpenCode(session, seq) {
    const controller = new AbortController();
    const signal = controller.signal;
    const route = location.hash;
    const delays = [1000, 2000, 4000, 8000, 8000];
    const refresh = $('ocRefresh');
    const {project, creator, revision, listed} = $('ocComposer').dataset;
    const scope = openCodeCreatorScope();
    scope.creator_project ||= creator;
    scope.creator_revision ||= revision;
    const key = 'kiOpenCodeDraft:v2:' + JSON.stringify([project, scope.creator_project, scope.creator_revision, session]);
    const prompt = $('ocPrompt');
    const toggle = $('ocSessionsToggle');
    toggle.onclick = () => toggle.setAttribute('aria-expanded', String(toggle.getAttribute('aria-expanded') !== 'true'));
    // Only explicit jumps move focus. Polling never scrolls the document.
    function jump(target) {
        target.focus({preventScroll:true});
        const box = target.getBoundingClientRect();
        if (box.top < 0 || box.bottom > innerHeight) target.scrollIntoView({block:'center', behavior:'instant'});
    }
    $('ocJumpDraft').onclick = () => jump(prompt);
    $('ocJumpRequests').onclick = () => {
        const requests = $('ocRequests');
        requests.scrollTop = 0;
        jump(requests);
    };
    const legacy = 'kiOpenCodeDraft:' + session;
    if (listed === 'true' && sessionStorage.getItem(legacy) != null) {
        if (!sessionStorage.getItem(key)) sessionStorage.setItem(key, JSON.stringify({text:sessionStorage.getItem(legacy)}));
        sessionStorage.removeItem(legacy);
    }
    prompt.value = JSON.parse(sessionStorage.getItem(key) || '{}').text || '';
    prompt.oninput = () => {
        // Even retyping identical text is a newer edit.
        sessionStorage.setItem(key, JSON.stringify({text:prompt.value, edit:crypto.randomUUID()}));
    };
    let timer, reading = false, stopped = false, accelerated = false, failures = 0;
    const view = openCodeSession = {
        signal, query:chatQuery(project, session), fresh:false, project, scope, session, key,
        writes:openCodeWrites.get(key) || new Map(),
        current:() => generation === seq && !signal.aborted && location.hash === route,
        close() {
            clearTimeout(timer);
            controller.abort();
        }
    };

    $('ocReview').onclick = () => {
        if (!view.current() || !view.fresh) return;
        for (const [key, item] of view.writes) {
            if (item.error && item.checked) view.writes.delete(key);
        }
        if (!view.writes.size) openCodeWrites.delete(view.key);
        sessionControls(view);
    };
    sessionControls(view);

    function schedule(ms) {
        clearTimeout(timer);
        timer = setTimeout(() => {
            timer = null;
            accelerated = false;
            poll();
        }, ms);
    }

    // A notification can shorten one healthy polling interval. It never starts
    // a second read, rearms a stopped session or changes an outage deadline.
    function wake() {
        if (!view.current() || stopped || reading || failures || accelerated || document.hidden) return;
        accelerated = true;
        schedule(220);
    }

    async function listen() {
        const response = await fetch('/api/v1/chat/events' + view.query, {signal});
        if (!response.ok || !view.current()) return;
        const reader = response.body.getReader();
        try {
            while (!(await reader.read()).done) wake();
        } finally {
            reader.releaseLock();
        }
    }

    async function poll(manual = false) {
        if (!view.current() || document.hidden || reading || stopped) return;
        reading = true;
        const serial = ++snapshotSequence;
        let received = false;
        try {
            const data = await sessionSnapshot(view);
            received = true;
            if (!view.current()) return;
            if (data?.session?.id && data.session.id !== session) throw Error('Unexpected session');
            paint(data, serial);
            failures = 0;
            schedule(1800);
        } catch (error) {
            if (!view.current()) return;
            if (error.status === 401) {
                kiAuth.authenticated = false;
                return render();
            }
            const transient = [502,503,504].includes(error.status) ||
                error.name === 'AbortError' || error instanceof TypeError;
            const reason = error.status ? 'HTTP ' + error.status :
                error.name === 'AbortError' ? 'Read timed out' : 'Unable to read session';
            const delay = !received && transient && !manual && delays[failures];
            stopped = !delay;
            refresh.hidden = !stopped;
            sessionStatus(view, false, 'Session stale · ' + reason + '. Actions paused. ' +
                (delay ? 'Retrying in ' + delay / 1000 + 's.' : 'Refresh to check again.'));
            if (delay) {
                failures++;
                schedule(delay);
            }
        } finally {
            reading = false;
        }
    }

    refresh.onclick = () => {
        if (!view.current() || !stopped || reading || document.hidden) return;
        refresh.hidden = true;
        stopped = false;
        sessionStatus(view, false, 'Session stale · Refreshing…');
        poll(true);
    };
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && !timer) poll();
    }, {signal});

    let lastTranscript = '', lastRequests = '', lastTasks = '', lastStatus = '', lastChange = '';
    let questionMarkup = new Map();
    function paint(data, serial) {
        const transcript = $('ocTranscript');
        const messages = data.messages.map(message => {
            const parts = message.parts.map(chatPart).join('');
            const error = message.info.error;
            if (!parts && !error) return '';
            return '<div class="oc-message" data-role="' + esc(message.info.role) + '"><strong>' + (message.info.role === 'user' ? 'Task' : 'OpenCode') +
                '</strong>' + parts + (error ? '<pre>' + esc(error.data?.message || error.name) + '</pre>' : '') + '</div>';
        }).join('') || empty('Send a prompt to begin.');
        if (lastTranscript !== messages) {
            const expanded = [...transcript.querySelectorAll('details[open]')].map(el => el.dataset.part);
            const atBottom = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 50;
            transcript.innerHTML = messages;
            transcript.querySelectorAll('details').forEach(el => el.open = expanded.includes(el.dataset.part));
            if (atBottom) transcript.scrollTop = transcript.scrollHeight;
            lastTranscript = messages;
        }
        const questions = new Map(data.questions.map(item => [item.id, chatQuestions(item)]));
        const requests = data.permissions.map(item => '<div class="oc-request"><strong>Permission requested · ' +
            esc(item.permission) + '</strong><pre>' + esc(pretty({
                patterns: item.patterns, details: item.metadata
            })) + '</pre>' +
            actions('<a href="' + esc($('ocAsk').hash) + '">Discuss in Specs</a>', btn('Deny', 'oc/permission/' + item.id + '/reject')) +
            '</div>').join('') + [...questions.values()].join('');
        if (requests !== lastRequests) {
            // Reuse unchanged questions when a sibling request disappears.
            const panel = $('ocRequests');
            const next = document.createElement('template');
            next.innerHTML = requests;
            for (const old of panel.querySelectorAll('[data-question]')) {
                const same = next.content.querySelector('[data-question="' + CSS.escape(old.dataset.question) + '"]');
                const id = old.dataset.question;
                if (same && questions.get(id) === questionMarkup.get(id)) same.replaceWith(old);
            }
            panel.replaceChildren(next.content);
            lastRequests = requests;
            questionMarkup = questions;
        }
        const busy = data.status.type !== 'idle';
        const nextTasks = JSON.stringify(data.tasks || []);
        openCodeTasks = data.tasks || [];
        if (nextTasks !== lastTasks) {
            renderOpenCodeTasks();
            lastTasks = nextTasks;
        }
        $('ocTitle').textContent = data.session.title || 'Session';
        reconcileWrites(view, serial, data);
        view.busy = busy;
        sessionStatus(view, true, data.status.message || (busy ? 'Agent working' : 'Ready for a task'));
        const changedTurns = data.messages.filter(({info}) => info.summary?.diffs?.length)
            .map(({info}) => info.id + ':' + info.summary.diffs.length).join(',');
        if (lastStatus && !busy && openCodeTab === 'diff' &&
                (lastStatus !== 'idle' || lastChange !== changedTurns)) openCodeInspect('diff', session);
        lastChange = changedTurns;
        lastStatus = data.status.type;
    }

    listen().catch(() => {}); // Polling continues independently if the stream drops.
    poll();
}

async function handleOpenCode([, action, request, reply], session) {
    const view = openCodeSession;
    if (['prompt','permission','question','rejectQuestion','cancel'].includes(action) &&
        (!view?.current() || !view.fresh || view.session !== session)) return;
    if (action === 'picker') return openCodeShowPicker();
    if (action === 'browse') return openCodeBrowseFolder(decodeURIComponent(request), true);
    if (action === 'choose' || action === 'choose-project') {
        const dialog = $('ocPicker');
        $('ocPickerError').textContent = '';
        try {
            const match = action === 'choose-project' ? await api('creator/projects/' + decodeURIComponent(request)) : null;
            const path = match ? match.repo : decodeURIComponent(request || '');
            if (!path) throw Error('Create the project checkout in Creator before opening it.');
            const info = await api('chat/project?' + new URLSearchParams({project:path, creator_project:match?.id || ''}));
            if (!dialog.open || !dialog.isConnected) return;
            const changed = info.project !== openCodeProject;
            if (changed || match) setOpenCodeProject(info.project, match?.id || info.creator_context?.project_id);
            dialog.close();
            if (changed && session) location.hash = 'services/opencode';
            else await render();
        } catch (error) {
            if (dialog.open && dialog.isConnected) $('ocPickerError').textContent = error.message;
        }
        return;
    }
    if (action === 'stop' && !confirm('Stop the KI OpenCode server and interrupt its active sessions?')) return;
    const data = {project: openCodeProject, session};
    if (['files', 'file', 'diff', 'tasks'].includes(action)) {
        return openCodeInspect(action, session, decodeURIComponent(request || ''));
    }
    if (action === 'create') {
        const created = await api('chat/create', data);
        location.hash = 'services/opencode/' + created.id;
        return;
    }
    if (action === 'prompt') {
        if (view.busy || !val('ocPrompt').trim()) return;
        return sessionWrite(view, action, {...view.scope, text:val('ocPrompt'), agent:val('ocAgent'), skill:$('ocSkill')?.value});
    }
    if (action === 'cancel') return view.busy && sessionWrite(view, action, {});
    if (action === 'permission') return sessionWrite(view, action, {request, reply});
    if (action === 'question' || action === 'rejectQuestion') {
        const group = document.querySelector('[data-question="' + CSS.escape(request) + '"]');
        const answers = [...group.querySelectorAll('[data-chat-question]')].map(field => [
            ...[...field.querySelectorAll('input:checked')].map(el => el.value),
            ...(field.querySelector('[data-custom]')?.value.trim() ? [field.querySelector('[data-custom]').value.trim()] : [])
        ]);
        if (action === 'question' && answers.some(answer => !answer.length)) throw Error('Answer each question.');
        return sessionWrite(view, action, {request, answers, reject: action === 'rejectQuestion'});
    }
    await api('chat/' + action, {...data, request, reply});
    if (action === 'start' || action === 'stop') await render();
}

let candidateBaseline = '';

function displayChecks(raw) {
    const checks = JSON.parse(raw || '[]');
    if (!checks.length) return empty('Run isolated checks before promotion.');
    return checks.map(check => row(esc(check.check || check.name), badge(check.passed ? 'passed' : 'failed'))).join('');
}

function candidateEdits() {
    return {spec: collectSpec('candidateSpec'), workflow: readWorkflow()};
}

function serviceCandidateReview(record) {
    const item = JSON.parse(record.body);
    const spec = item.candidate.spec;
    const revision = spec?.build_revision;
    const editable = item.status !== 'promoted' && !revision?.change;
    return sec('Service specification', row('Port', esc(item.port)) +
        (revision ? row('Built from', link(revision.change ? 'specs/' + revision.change + '/' + revision.revision : 'serviceBuilder/spec/' + revision.id, 'Approved requirements')) : '') +
        (editable ? specForm('candidateSpec', spec, true) : '') +
        '<details' + (editable ? '' : ' open') + '><summary>Generated Markdown</summary><pre>' +
        esc(spec?.markdown || '') + '</pre></details>' +
        (editable ? '<details><summary>Workflow</summary>' +
            workflowEditor(item.candidate.workflow || defaultWorkflow('graph'), 'candidate:' + item.id) + '</details>' : '') +
        (editable ? actions(btn('Save spec and workflow', 'candidateSave')) : '')) +
        sec('Checks', displayChecks(record.checks) +
            (spec?.acceptance?.length ? '<p>Review these acceptance criteria separately.</p><ul>' +
                spec.acceptance.map(value => '<li>' + esc(value) + '</li>').join('') + '</ul>' : '') +
            (item.status !== 'promoted' ? actions(btn('Run isolated checks', 'serviceCheck'),
                ...(item.status === 'verified' ? [btn('Promote service', 'servicePromote', true)] : [])) : '')) +
        sec('Implementation', '<details><summary>Source and implementation plan</summary><pre>' +
            esc(item.candidate.source) + '</pre><pre>' +
            esc(pretty({api: item.candidate.api_contract, plan: item.candidate.plan, checks: item.candidate.checks})) +
            '</pre></details>');
}

function scheduleRows(rows = state.schedules) {
    return rows.map(s => row(link('schedules/' + s.id, s.definition.tool) + '<br><small>' + esc('v'+s.definition.v+' · '+s.definition.time+' · '+s.definition.zone) + '</small>', s.definition.enabled === false ? 'Paused' : esc(date(s.due)))).join('') || empty('No scheduled tasks.')
}

function endpoint() {
    return sec('Inference endpoint', '<code class="endpoint">' + esc(state.endpoint) + '</code>' + actions(btn('Copy URL', 'copy'), btn('Copy client key', 'clientkey')))
}

const manualSections = {
    background: 'About KI',
    find: 'Find a spec',
    update: 'Update a spec',
    directories: 'Directories'
};

function manualLink(href, text) {
    return '<a href="' + esc(href) + '">' + esc(text) + '</a>';
}

async function manualPage(tab, project) {
    const active = Object.hasOwn(manualSections, tab) ? tab : 'background';
    const tabs = Object.entries(manualSections).map(([id, label]) =>
        '<a href="#about/' + id + '"' + (active === id ? ' aria-current="page"' : '') +
        '>' + esc(label) + '</a>').join('');
    let content;
    if (active === 'background') {
        content = '<p>KI is your local AI hub on the Mac. Use it to run models, manage services and tools, and schedule work. Creator is where you review project requirements, plans, acceptance evidence, and version records.</p>' +
            '<p>Storylight is one example. The Mac studio owns its books and does the processing. The iPhone companion reads offline snapshots and can send suggestions back for review.</p>';
    } else if (active === 'find') {
        content = '<p>' + manualLink('#specs','Browse Specs') + ' to find a file by project or name. For component history, ' + manualLink('/creator/#/projects', 'Open projects') + '</p>' +
            '<ol><li>In <strong>Projects</strong>, choose your project.</li>' +
            '<li>Open <strong>Review Specs</strong> and select <strong>Project spec</strong> or the component you want to inspect. ' +
            'Look for <strong>Project revision history</strong> or the component’s revision history to read an earlier draft.</li>' +
            '<li>Open <strong>Versions</strong> for the project checkpoint, when available, or <strong>Pinned versions</strong> for dependency releases.</li></ol>' +
            '<p>If the project has no spec yet, open Specs chat and describe what you want to build and ask for a draft.</p>' +
            '<p>Open the ' + manualLink('/creator/#/catalog', 'KI Catalog') +
            ' to find a published tool or service and select its version. Open its owning project or release details when available. ' +
            'Native app entries live in ' + manualLink('/creator/#/catalog/ios-app', 'iOS Apps') + '.</p>';
    } else if (active === 'update') {
        content = '<dl class="manual-steps">' +
            '<dt>Project requirements</dt><dd>In <a href="#specs">Specs</a>, choose <strong>Draft from this spec</strong> on a baseline or <strong>Edit spec</strong> on a current change. Preview the Markdown and choose <strong>Save revision</strong>.</dd>' +
            '<dt>Component spec</dt><dd>Use <strong>Edit spec → Save requirements revision</strong> where available. Use <strong>Read checkout edit</strong> to review an edit to the component’s existing source file. Start from the published catalogue entry to refine a release.</dd>' +
            '<dt>iOS app</dt><dd>In <strong>KI Catalog → iOS Apps</strong>, open the app and choose <strong>Edit draft</strong> or <strong>Edit or refine draft</strong>. Save the revision, then record build and device checks against it.</dd>' +
            '<dt>Repository-maintained spec</dt><dd>Use <a href="#about/directories">Directories</a> to find the KI checkout. Open the feature under <code>specs/</code>, edit the spec and affected plan or tasks, and review the Git diff. For an active Creator-managed revision, bring the edit through Creator review.</dd></dl>' +
            '<p>To start implementation, send <strong>/queue</strong> in Specs chat and confirm the saved revision. Follow its checks in Specs. Publication records a release, and installation activates it on the intended host or device.</p>';
    } else {
        const result = await api('manual/directories' + (project ? '?' + new URLSearchParams({project}) : ''));
        const projectSelect = '<label>Creator project<select id="manual-project"><option value="">Choose a project</option>' +
            result.projects.map(item => '<option value="' + esc(item.id) + '"' +
                (item.id === project ? ' selected' : '') + '>' + esc(item.title) + '</option>').join('') + '</select></label>';
        content = projectSelect + result.directories.map(item => row(
            '<strong>' + esc(item.title) + '</strong><br><small>' + esc(item.description) + '</small>' +
            '<br><code id="manual-path-' + esc(item.id) + '">' + esc(item.path || 'Unavailable') + '</code>' +
            '<br><small>' + esc(item.origin) + (item.available ? '' : ' · Unavailable on this Mac') + '</small>' +
            (item.files?.length ? '<ul>' + item.files.map(file => '<li><code>' + esc(file) + '</code></li>').join('') + '</ul>' : ''),
            item.available ? '<button data-act="manual-copy/' + esc(item.id) + '" aria-label="Copy path for ' +
                esc(item.title) + '">Copy path</button>' : ''
        )).join('');
    }
    return '<h1>About &amp; Manual</h1><nav class="manual-nav" aria-label="Manual sections">' + tabs + '</nav>' +
        '<section class="manual-content"><h2>' + esc(manualSections[active]) + '</h2>' + content + '</section>';
}

async function render() {
    const seq = ++generation;
    openCodeSession?.close();
    openCodeSession = null;
    const [page = 'inference', id, version, selected, creatorRevision] = path();
    const workspaceMode = page === 'services' && id === 'opencode' && kiAuth.authenticated;
    document.body.classList.toggle('oc-mode', workspaceMode);
    navigation(page);
    if (!kiAuth.authenticated) {
        unsavedSpecs.clear();
        $('connection').textContent = 'Locked';
        $('runtime').textContent = 'Local AI hub';
        $('crumb').textContent = 'Workspace';
        $('app').innerHTML = '<h1>Open KI</h1>' + sec('Operator access',
            '<form id="kiUnlock"><label>KI operator key<input id="key" type="password" required></label>' +
            '<button class="primary" type="submit">Unlock KI</button></form>');
        return
    }
    if (page === 'creator') { location.replace('/creator/#/projects'); return; }
    if (page === 'services' && id === 'inventory') { location.replace('/inventory/'); return; }
    if (page === 'services' && id === 'creator') {
        const target = version ? '#/' + encodeURIComponent(version) + '/review/' +
            encodeURIComponent(selected || 'brief') : '';
        location.replace('/creator/' + target);
        return;
    }
    const builderRoute = page === 'builder' || (page === 'serviceBuilder' && (!id || id === 'spec'));
    if (builderRoute || (page === 'tools' && ['new', 'tool-builder', 'service-builder'].includes(id))) {
        const kind = page === 'serviceBuilder' || id === 'service-builder' ? 'service' : 'tool';
        const params = new URLSearchParams({component: kind});
        if (id === 'spec' && version) params.set('builder', version);
        history.replaceState(null, '', '#specs/new/' + params);
        return render();
    }
    if (page === 'specs') {
        const body = await changePage(id, version);
        if (seq !== generation) return;
        $('app').innerHTML = body;
        $('connection').textContent = '● Hub connected';
        $('crumb').textContent = 'Workspace / Specs';
        return;
    }
    if (page === 'about') {
        const body = await manualPage(id, version);
        if (seq !== generation) return;
        $('app').innerHTML = body;
        $('connection').textContent = '● Hub connected';
        $('crumb').textContent = 'Workspace / About & Manual';
        return;
    }
    const artifact = /^artifact-(tool|service)-([a-z][a-z0-9_-]{0,63})$/.exec(version || '');
    if (page === 'services' && id === 'opencode' && artifact) {
        const [entry] = await api('creator/catalog?' + new URLSearchParams({kind:artifact[1], id:artifact[2]}));
        if (seq !== generation) return;
        if (!entry?.repo_exists) throw Error('Create the artifact checkout by opening a refinement first');
        setOpenCodeProject(entry.repo, selected, creatorRevision);
        history.replaceState(null, '', '#services/opencode');
        return render();
    }
    if (page === 'services' && id === 'opencode' && /^project-[a-f0-9]{32}$/.test(version || '')) {
        const project = await api('creator/projects/' + version.slice(8));
        if (seq !== generation) return;
        const component = Object.values(project.specs).find(item => item.revision === selected);
        const checkout = component?.refinement?.repo || project.repo;
        if (!checkout) throw Error('Create the project checkout in Creator first');
        setOpenCodeProject(checkout, project.id, selected);
        history.replaceState(null, '', '#services/opencode');
        return render();
    }
    if (page === 'services' && id === 'opencode' && /^repair-[a-f0-9]{32}$/.test(version || '')) {
        const project = await api('creator/projects/' + version.slice(7));
        if (seq !== generation) return;
        const item = Object.values(project.specs).find(item => item.revision === selected);
        if (!item?.repair_checkout || item.repair_checkout.approval !== item.approval?.commit) {
            throw Error('Open a repair checkout for the current approval in Creator first');
        }
        setOpenCodeProject(item.repair_checkout.path, project.id, item.revision);
        history.replaceState(null, '', '#services/opencode');
        return render();
    }
    if (workspaceMode) {
        const runtime = await api('chat/status');
        if (seq !== generation) return;
        const workspace = await openCodePage(version, runtime);
        if (seq !== generation) return;
        $('app').innerHTML = workspace;
        openCodeTasks = [];
        openCodeLocation = '';
        openCodeInspect(version ? 'diff' : 'files', version);
        if (version && $('ocTranscript')) refreshOpenCode(version, seq);
        return;
    }
    const snapshot = await api('state');
    if (seq !== generation) return;
    state = snapshot;
    const s = state.service;
    $('runtime').innerHTML = '<small>Inference · ' + esc(runtimeName(s.runtime)) + '</small>' +
        esc(isRunning(s) ? s.model || 'Running' : serviceLabels[s.state] || 'Unknown');
    $('connection').textContent = '● Hub connected';
    $('crumb').textContent = 'Workspace / ' + (nav[page] || 'Overview');
    let mount, title = nav[page] || 'Overview',
        body = '';
    if (page === 'evaluations') {
        const report = await evaluationReport();
        if (seq === generation) evaluationWorkspace($('app'), snapshot, report, id);
        return;
    }
    if (page === 'inference') {
        const profiles = await api('inference/profiles');
        if (seq !== generation) return;
        inferenceWorkspace.mount($('app'), snapshot, profiles);
        return;
    } else if (page === 'overview') {
        body = overviewPage();
    } else if (page === 'services' && !id) {
        body = serviceDirectory();
    } else if (page === 'services' && id === 'savour') {
        title = 'Savour';
        body = savourPage();
    } else if (page === 'services' && id === 'learning' && state.learning) {
        const service = serviceStatusItems().find(item => item.id === 'learning');
        title = service.name;
        body = serviceRows([service]) + (['conflict','unavailable'].includes(service.state) ? '' : actions(btn('Restart Learning','learningRestart')));
    } else if (page === 'services' && id === 'storylight') {
        const sl = state.storylight;
        title = 'Storylight';
        body = sec('Service status', row('Status', serviceBadge(sl.state === 'ready' && !sl.owned ? 'external' : sl.state) + serviceReason(sl)) + row('Last run', serviceTime(sl.last_started, 'Not recorded')) + row('Listener', esc(sl.owner || '—') + ' ' + esc(sl.pid || '')) + row('Address', esc(sl.address || '127.0.0.1:' + (sl.port || 4567))) + (sl.reason ? '' : row('Projects', esc(sl.projects_root || '—'))) + row('Desired state', esc(sl.desired || 'stopped')) + actions(...(sl.owned && ['ready','unhealthy'].includes(sl.state) ? [btn('Stop service', 'storylightStop'), btn('Restart service', 'storylightRestart')] : sl.state === 'stopped' ? [btn('Start service', 'storylightStart', true)] : [])))
    } else if (page === 'services' && id === 'comfyui') {
        const service = serviceStatusItems().find(item => item.id === id);
        title = service.name;
        body = sec('Image Generation service', serviceRows([service]) +
            row('API', '<a href="http://127.0.0.1:8188/" target="_blank" rel="noopener">Open ComfyUI</a>') +
            (service.reason ? '' : row('Runtime', '<code>' + esc(service.workspace || '—') + '</code>')));
    } else if (page === 'services' && (state.managed_services || []).some(item => item.id === id)) {
        const service = state.managed_services.find(item => item.id === id);
        title = id;
        const controls = [];
        if (service.owned && ['ready', 'unhealthy'].includes(service.state)) {
            controls.push(btn('Stop service', 'managedStop'));
            if (service.can_launch !== false) controls.push(btn('Restart service', 'managedRestart'));
        } else if (service.can_launch !== false && ['stopped', 'failed'].includes(service.state)) {
            controls.push(btn('Start service', 'managedStart', true));
        }
        body = sec('Managed service', row('Status', serviceBadge(service.state) + serviceReason(service)) + row('Last run', serviceTime(service.last_started, 'Not recorded')) + row('Version', 'v' + esc(service.version)) + row('Listener', esc(service.owner || '—') + ' ' + esc(service.pid || '')) + row('Address', esc(service.address || '127.0.0.1:' + service.port)) + (service.reason ? '' : row('Workspace', '<code>' + esc(service.workspace) + '</code>')) + actions(...controls,...(service.workflow?.mode==='graph'?[btn('Run service workflow','serviceWorkflowRun')]:[])) + (service.versions.length > 1 ? '<label>Restore prior version<select id="serviceVersion">' + service.versions.filter(v=>v!==service.version).map(v=>'<option>'+esc(v)+'</option>').join('') + '</select></label>' + btn('Roll back', 'managedRollback') : '')) + '<details class="ki-device"><summary>Definition and workflow</summary>' + sec('Definition spec',specForm('managedSpec',service.spec,true)+'<details><summary>Generated Markdown</summary><pre>'+esc(service.spec?.markdown||'')+'</pre></details>') + sec('Operator workflow',workflowEditor(service.workflow,'managed:'+id)+actions(btn('Save as new service version','managedDefinitionSave'))) + '</details>' + sec('Workflow input',input('Input · JSON','workflowInput','{}',true));
    } else if (page === 'apps' || (page === 'services' && ['xcode', 'vscode'].includes(id))) {
        const apps = state.applications.filter(app => app.id !== 'opencode');
        const app = apps.find(item => item.id === id);
        if (app) {
            title = app.name;
            body = sec('Application status', row('Status', app.reason ? serviceBadge(app.state) + serviceReason(app) : badge(app.state)) +
                row('Process IDs', esc(app.pids.join(', ') || '—')) + (app.reason ? '' : row('Application', esc(app.path))));
        } else {
            body = appDirectory(apps);
        }
    } else if (page === 'services') {
        title = runtimeName(s.runtime);
        body = sec('Service controls', row('<code>' + esc(s.address || '127.0.0.1:18080') + '</code>', serviceBadge(s.state === 'ready' && s.ownership === 'reused' ? 'external' : s.state) + serviceReason(s)) + row('Listener', esc(s.owner || '—') + ' ' + esc(s.pid || '')) + row('Model', esc(s.model || s.selected)) + row('Ownership', esc(s.ownership || '—')) + row('Desired state', esc(s.desired)) + row('Last run', serviceTime(s.last_started ?? (s.ownership === 'managed' ? s.started : null), 'Not recorded')) + row('Last exit', esc(s.last_exit ?? '—')) +
            row('Active context',s.active_context ? esc(s.active_context.toLocaleString())+' tokens' : 'Unavailable')+
            '<label>Context size for next launch (tokens)<input id="context" type="number" step="1" min="1" max="2147483647" value="'+esc(s.context_size)+'"></label>'+actions(btn('Save context size','settings'))+
            '<label>Model to start<select id="model">' + state.models.filter(m => m.available && (m.runtime || 'ki') === (s.runtime || 'ki')).map(m => '<option ' + (m.id === s.selected ? 'selected' : '') + '>' + esc(m.id) + '</option>').join('') + '</select></label>' +
            actions(...(['stopped', 'failed'].includes(s.state) ? [btn('Start service', 'start', true)] : []), ...(s.ownership === 'managed' ? [btn('Stop', 'stop'), btn('Restart', 'restart')] : []), ...(s.state === 'external' ? [btn('Reuse endpoint', 'reuse', true), btn('Take over', 'takeover')] : [])) +
            (s.state === 'unavailable' ? '' : check('Start at login', 'auto', s.auto))) + endpoint() + sec('Recent service output', '<pre>' + esc((await api('log')).log || 'No KI-managed output yet.') + '</pre>');
    } else if (page === 'serviceBuilder') {
        const candidates = await api('service-builder/candidates');
        if (seq !== generation) return;
        const candidate = candidates.find(item => item.id === id);
        if (!candidate) throw Error('Service candidate unavailable');
        title = 'Service candidate';
        body = serviceCandidateReview(candidate);
    } else if (page === 'tools' && !id) {
        body = toolLibrary(await api('tool-library'));
    } else if (page === 'tools') {
        if (version) {
            const definition = await api('tools/' + id + '/' + version);
            if (seq === generation) $('app').innerHTML = '<h1>' + esc(id) + ' · v' + esc(version) + '</h1>' + sec('Published spec', '<pre>' + esc(definition.spec?.markdown||'') + '</pre>') + sec('Published workflow', '<details><summary>Graph definition</summary><pre>' + esc(pretty(definition.workflow||{})) + '</pre></details>') + sec('Implementation', '<details><summary>Published source</summary><pre>' + esc(definition.code) + '</pre></details>') + sec('Example input', '<pre>' + esc(pretty(definition.sample)) + '</pre>') + link('tools/' + id, 'Open tool workspace');
            return;
        }
        title = id;
        const t = await api('tools/' + id);
        const draft = t.draft;
        const revision = draft.spec?.build_revision;
        if (revision?.change && !t.versions.length) {
            const source = link('specs/' + revision.change + '/' + revision.revision, 'Open approved spec');
            const fixture = t.fixture ? link('runs/' + t.fixture.run, t.fixture.passed ? 'Passed' : 'Failed') : badge('Pending');
            body = sec('Tool candidate', source + '<p>' + esc(draft.spec.purpose) + '</p>' +
                row('Example input', '<code>' + esc(pretty(draft.sample)) + '</code>') +
                row('Expected result', '<code>' + esc(pretty(draft.expected)) + '</code>') +
                row('Example check', fixture) + (t.fixture?.passed ? actions(btn('Publish checked tool', 'publishCheckedTool', true)) : '')) +
                sec('Implementation', '<pre>' + esc(draft.code) + '</pre>');
            if (seq === generation) $('app').innerHTML = '<h1>' + esc(title) + '</h1>' + body;
            return;
        }
        const edit = sec('Tool specification', input('Tool ID', 'toolId', id === 'new' ? '' : id) +
            (revision ? row('Built from', link(revision.change ? 'specs/' + revision.change + '/' + revision.revision : 'builder/spec/' + revision.id, 'Approved requirements')) : '') +
            specForm('toolSpec', draft.spec, false) +
            '<details><summary>Input and output contracts</summary>' +
            input('Input schema', 'inputSchema', pretty(draft.input_schema || {}), true) +
            input('Result schema', 'outputSchema', pretty(draft.output_schema || {}), true) + '</details>' +
            '<details><summary>Generated Markdown</summary><pre>' +
            esc(draft.spec?.markdown || specMarkdown(draft.spec || {})) + '</pre></details>' +
            actions(btn('Save draft', 'save', true)));
        const checks = sec('Checks', input('Sample input · JSON', 'sample', pretty(draft.sample), true) +
            ('expected' in draft ? input('Expected output · JSON', 'expected', pretty(draft.expected), true) : '') +
            (revision ? row('Saved draft example', t.fixture ?
                link('runs/' + t.fixture.run, t.fixture.passed ? 'Passed' : 'Failed') : badge('Needs check')) : '') +
            (id === 'new' ? '' : actions(btn('Run example check', 'test'), btn('Promote version', 'promote'))));
        const graph = sec('Workflow', '<details open><summary>Workflow graph</summary>' +
            check('Execute workflow graph', 'workflowMode', draft.workflow?.mode === 'graph') +
            workflowEditor(draft.workflow, 'tool:' + id) + '</details>');
        const implementation = sec('Implementation', '<details><summary>Source and runtime settings</summary>' +
            input('Python source · run(data)', 'code', draft.code, true) +
            check('Allow outbound network', 'network', draft.network) +
            check('Keep run payloads in memory', 'sensitive', draft.sensitive) + '</details>');
        const active = state.tools.find(tool=>tool.id===id)?.active || t.versions[0];
        const published = active && await api('tools/'+id+'/'+active);
        const panels = active ? {Run:'<div id="published"></div>'} : {};
        panels.Draft=edit+implementation;
        panels.Checks=sec(active ? 'Access changes from active v'+active : 'Requested access',
            '<p id="grant-diff" role="status"></p>')+checks;
        if (t.fixture && 'expected' in draft && !draft.sensitive) {
            const checked = await api('runs/'+t.fixture.run);
            panels.Checks+=sec('Last saved example', '<div class="ki-columns"><div>Expected<pre>'+
                esc(pretty(draft.expected))+'</pre></div><div>Actual<pre>'+
                esc(checked.error || pretty(checked.result))+'</pre></div></div>');
        }
        panels.Workflow=graph;
        if (active) panels.Versions=sec('Published versions', actions(btn('Set active version','rollback'))+
            t.versions.map(v=>row(link('tools/'+id+'/'+v,'View version '+v),v===active?'Active':'Published')).join(''));
        body=toolPanels(t,active,panels);
        mount=()=>wireTool(id,published);
    } else if (page === 'runs' && !id) {
        body = sec('Inference queue', state.queue.map(i => row(esc(i.model) + ' · ' + badge(i.state), i.state === 'running' ? '' : btn('Cancel', 'qcancel/' + i.id))).join('') || empty('Queue is clear.')) + sec('Run history',runFilters());
        mount=wireHistory;
    } else if (page === 'runs') {
        const r = await api('runs/' + id);
        title = r.tool;
        body = sec('Run details', row('State', badge(r.state)) + row('Version', r.v && state.tools.some(t=>t.id===r.tool) ?
            link('tools/'+r.tool+'/'+r.v,'v'+r.v) : esc(r.v || 'draft')) +
            row('Queued',esc(date(r.created))) + row('Started', r.started ? esc(date(r.started)) : 'Not recorded') +
            row('Finished',r.ended ? esc(date(r.ended)) : 'Not recorded') +
            row('Initiator',runOrigin(r)==='Scheduled' ? link('schedules/'+r.origin,'Open schedule') : esc(r.origin)) + actions(...(['queued', 'running'].includes(r.state) ? [btn('Cancel run', 'cancel')] : ['failed', 'interrupted', 'timed-out', 'cancelled'].includes(r.state) && r.input != null && r.v && !r.rkey?.startsWith('creator-') && !['tool-builder','service-builder'].includes(r.tool) ? [btn('Retry', 'retry')] : []))) + sec('Result', (r.state === 'completed' && ['tool-builder', 'service-builder'].includes(r.tool)) ?
            '<details><summary>Builder output</summary><pre>' + esc(pretty(r.result)) + '</pre></details>' :
            (r.result && typeof r.result==='object' && !Array.isArray(r.result) ?
                Object.entries(r.result).filter(([,value])=>['number','boolean'].includes(typeof value)).slice(0,4)
                    .map(([k,v])=>row(esc(k),'<strong>'+esc(v)+'</strong>')).join('') : '') +
            '<pre>' + esc(r.error || pretty(r.result)) + '</pre>')
        if (['tool-builder', 'service-builder'].includes(r.tool) && r.input) {
            const revision = JSON.parse(r.input).spec?.build_revision;
            if (revision?.change) body += actions(link('specs/' + revision.change + '/' + revision.revision, 'Open approved spec'));
            else if (revision) body += actions(link((r.tool === 'tool-builder' ? 'builder' : 'serviceBuilder') +
                '/spec/' + revision.id, 'Return to spec revision ' + revision.number));
        }
        if (r.input != null && r.v && !['tool-builder','service-builder'].includes(r.tool)) {
            body+= '<details class="ki-device"><summary>Recorded input</summary><pre>'+esc(r.input)+'</pre></details>';
        }
        if ('fixture_passed' in r) body+=sec('Acceptance fixture',badge(r.fixture_passed?'passed':'mismatch'));
        if (r.build_attempts?.length) body += sec('Generation attempts', r.build_attempts.map(attempt =>
            row('Attempt ' + esc(attempt.attempt) + ' · ' + esc(attempt.result),
                esc([attempt.model, attempt.finish_reason, attempt.usage?.completion_tokens ?
                    attempt.usage.completion_tokens + ' generated tokens' : null].filter(Boolean).join(' · ')))).join('') +
            '<details><summary>Attempt evidence</summary><pre>' + esc(pretty(r.build_attempts)) + '</pre></details>');
        if (r.diagnostic) {
            const diagnostic = r.diagnostic;
            const location = diagnostic.line ? 'Line ' + diagnostic.line +
                (diagnostic.column ? ', column ' + diagnostic.column : '') : '';
            body = sec('Failure details', row('Stage', esc(diagnostic.stage)) +
                '<p>' + esc(diagnostic.summary) + '</p>' + (location ? '<p>' + esc(location) + '</p>' : '') +
                '<p>' + esc(diagnostic.next_step) + '</p>' +
                '<details><summary>Diagnostic JSON</summary><pre id="run-diagnostic">' +
                esc(pretty(diagnostic)) + '</pre>' + btn('Copy diagnostic', 'copy-diagnostic') + '</details>') + body;
        }
        if(r.tool==='service-builder' && !JSON.parse(r.input || '{}')?.spec?.build_revision?.change && r.v>0 && r.state==='completed' && r.result){
            const generated=r.result;
            body+=sec('Review service candidate',row('Service ID',esc(generated.id))+'<details><summary>Source</summary><pre>'+esc(generated.candidate.source)+'</pre></details>'+actions(btn('Create isolated candidate','serviceImport',true)));
        }
        if(r.tool==='tool-builder' && !JSON.parse(r.input || '{}')?.spec?.build_revision?.change && r.v>0 && r.state==='completed' && r.result){
            const candidate=r.result.draft?r.result:r.result.result;
            if(candidate?.draft) body+=sec('Review candidate',row('Tool ID',esc(candidate.id))+'<details><summary>Source</summary><pre>'+esc(candidate.draft.code)+'</pre></details>'+actions(btn('Create unpublished draft','importcandidate',true)));
        }
    } else if (page === 'models' && !id) {
        body=inventoryPage();
        mount=wireInventory;
    } else if (page === 'models') {
        title = id;
        const m = state.models.find(m => m.id === id);
        const card = await api('models/' + id);
        const notes = card.notes;
        body = (m ? modelActions(m) : link('models','Model inventory')) + sec('Local artifact', '<pre>' + esc(m?.file || 'Unavailable') + '</pre>' + row('Serving endpoint', s.state==='ready' && s.model === id ? link('services/llama', runtimeName(s.runtime)) : 'Idle')) + sec('Performance notes', input('Observation', 'note', '', true) + btn('Add note', 'note', true) + notes.map(n => row(esc(n.note), esc(date(n.at)))).join('')) +
            sec('Local smoke suite', input('Suite ID', 'suiteName', 'local-smoke') + input('Cases · JSON', 'cases', pretty([{
                    name: 'Marker',
                    prompt: 'Reply exactly KI_OK',
                    contains: 'KI_OK'
                }]), true) + actions(btn('Save suite version', 'suite')) +
                (state.suites.length ? '<label>Suite version<select id="suite">' + state.suites.map(x => '<option>' + esc(x.id) + '/' + x.revision + '</option>').join('') + '</select></label>' + btn('Run evaluation', 'evaluate', true) : '')) +
            sec('Local smoke history', card.evaluations.map(e => '<details><summary>' + esc(e.suite) + ' v' + e.revision + ' · ' + esc(e.state) + ' · ' + esc(date(e.at)) + '</summary><pre>' + esc(pretty({
                settings: JSON.parse(e.settings),
                cases: JSON.parse(e.result || '[]')
            })) + '</pre></details>').join('') || empty('No evaluations yet.'))
    } else if (page === 'schedules' && !id) {
        body = scheduleList();
    } else if (page === 'schedules') {
        const selected = state.schedules.find(s=>s.id===id);
        title = id==='new' ? 'Create schedule' : 'Edit schedule';
        if (id!=='new' && !selected) body=empty('Schedule unavailable.');
        else {
            const editor=await scheduleEditor(selected);
            body=editor.body;
            if (editor.definition) mount=()=>wireSchedule(editor.definition);
        }
    }
    if (seq === generation) {
        if (id && nav[page]) $('crumb').innerHTML = link(page,nav[page]) + ' / ' + esc(title);
        $('app').innerHTML = '<h1>' + esc(title) + '</h1>' + body;
        drawWorkflow();
        mount?.();
        if ($('candidateSpecName')) candidateBaseline = JSON.stringify(candidateEdits());
    }
}
async function handle(a) {
    const [page, id, version, selected] = path();
    if (a.startsWith('manual-copy/')) {
        const target = $('manual-path-' + a.split('/')[1]);
        if (!target) return;
        await navigator.clipboard.writeText(target.textContent);
        notice('Path copied');
        return;
    }
    if (a.startsWith('service-row/')) {
        const [, serviceId, action] = a.split('/');
        return handleServiceRow(serviceId, action);
    }
    if (a === 'oc/recheck') return render();
    if (a.startsWith('oc/')) return handleOpenCode(a.split('/'), version);
    if(a==='wfAdd'){
        syncWorkflowDom();const type=val('wfNewType'),n=editingWorkflow.nodes.length;
        const config={tool:{tool:'',input:{$ref:'upstream'}},model:{model:'',prompt:'{{input.text}}',format:'text'},service:{service:'llama-cpp',action:'status',data:{}},condition:{left:{$ref:'upstream'},operator:'truthy',right:null}}[type]||{};
        editingWorkflow.nodes.push({id:type+'_'+crypto.randomUUID().replaceAll('-','').slice(0,7),type,x:80+(n%3)*330,y:230+Math.floor(n/3)*210,config});
        $('wfCanvas').insertAdjacentHTML('beforeend',wfNodeHtml(editingWorkflow.nodes.at(-1)));drawWorkflow();return;
    }
    if(a.startsWith('wfRemove/')){
        syncWorkflowDom();const nodeId=a.slice(9);
        if(['input','output'].includes(nodeId))throw Error('Input and output nodes cannot be removed');
        editingWorkflow.nodes=editingWorkflow.nodes.filter(n=>n.id!==nodeId);editingWorkflow.edges=editingWorkflow.edges.filter(e=>e.from!==nodeId&&e.to!==nodeId);
        $('wfCanvas').querySelector('[data-wfnode="'+CSS.escape(nodeId)+'"]')?.remove();drawWorkflow();return;
    }
    if(a.startsWith('wfEdgeRemove/')){
        syncWorkflowDom();editingWorkflow.edges.splice(Number(a.slice(13)),1);drawWorkflow();return;
    }
    if (a === 'promote' && !confirm($('grant-diff').textContent+'\nSave and promote this draft as a new published version?')) return;
    if (a === 'rollback' && !confirm('Make v'+val('version')+' active? Existing schedules keep their pinned version.')) return;
    if (a === 'lock') {
        await kiAuth.lock();
        return render()
    }
    if(a==='serviceImport'){const candidate=await api('service-builder/from-run',{run:id});location.hash='serviceBuilder/'+candidate.id;return}
    if(a==='candidateSave'){
        await api('service-builder/candidate-save', {id, ...candidateEdits()});
        notice('Spec and workflow saved');
        return render();
    }
    if ($('candidateSpecName') && ['serviceCheck', 'servicePromote'].includes(a) && JSON.stringify(candidateEdits()) !== candidateBaseline) {
        throw Error('Save the candidate edits before continuing.');
    }
    if (a === 'serviceCheck') {
        try {
            await api('service-builder/check', {id});
            notice('Isolated checks completed');
        } catch (error) {
            await render();
            return notice(error.message);
        }
    }
    if (a === 'publishCheckedTool') {
        await api('tools/promote', {id});
        return render();
    }
    if(a==='servicePromote'){if(!confirm('Promote this verified service definition into the KI catalog?'))return;await api('service-builder/promote',{id})}
    if(a==='storylightStart'){await api('storylight/start',{})}
    if(a==='storylightStop'){if(!confirm('Stop the KI-managed Storylight service?'))return;await api('storylight/stop',{})}
    if(a==='storylightRestart'){if(!confirm('Restart Storylight?'))return;await api('storylight/restart',{})}
    if(a==='learningRestart') await api('learning-lifecycle/restart', {});
    if (a === 'savourOpen') {
        const handoff = await api('savour/open', {});
        location.assign(handoff.url);
        return;
    }
    if (a === 'savourRestart' || a === 'savourStop') {
        const action = a === 'savourStop' ? 'stop' : 'restart';
        if (!confirm(action === 'stop' ? 'Stop Savour?' : 'Restart Savour?')) return;
        await api('savour-lifecycle/' + action, {});
    }
    if(a==='managedStart'||a==='managedStop'||a==='managedRestart'){
        if(a!=='managedStart'&&!confirm((a==='managedStop'?'Stop':'Restart')+' '+id+'?'))return;
        await api('services/lifecycle',{id,action:a==='managedStart'?'start':a==='managedStop'?'stop':'restart'});
    }
    if(a==='managedRollback'){
        if(!confirm('Create a new active version from v'+val('serviceVersion')+'?'))return;
        await api('service-builder/rollback',{id,version:Number(val('serviceVersion'))});
    }
    if(a==='serviceWorkflowRun'){
        const service=state.managed_services.find(x=>x.id===id);
        const run=await api('runs',{tool:id,v:Number(service.version),input:JSON.parse(val('workflowInput')),via:'direct'},{'Idempotency-Key':crypto.randomUUID()});
        location.hash='runs/'+run.id;return;
    }
    if(a==='managedDefinitionSave'){
        const service=state.managed_services.find(x=>x.id===id);
        await api('service-builder/update-definition',{id,version:Number(service.version),spec:collectSpec('managedSpec',service.spec?.inputs,service.spec?.outputs),workflow:readWorkflow()});
        notice('New service definition version created');return render();
    }
    if(a==='importcandidate'){const tool=await api('tools/from-builder',{run:id});location.hash='tools/'+tool.id;return}
    if (a === 'newschedule') {
        location.hash = 'schedules/new';
        return
    }
    if (a === 'copy-diagnostic') {
        await navigator.clipboard.writeText($('run-diagnostic').textContent);
        notice('Diagnostic copied');
        return;
    }
    if (['copy', 'clientkey'].includes(a)) {
        const value = a === 'copy' ? state.endpoint : (await api('client-key')).key;
        await navigator.clipboard.writeText(value);
        notice('Copied');
        return
    }
    if (['start', 'stop', 'restart', 'reuse', 'takeover', 'auto','settings'].includes(a)) {
        if (a === 'takeover' && !confirm('Take control of PID ' + state.service.pid + '? KI will manage stops and restarts using the local llama.cpp launch recipe.')) return;
        await api('service/' + a, {
            model: $('model')?.value,
            context_size: Number(val('context')),
            pid: state.service.pid,
            token: state.service.token,
            enabled: $('auto')?.checked
        });
    } else if (['save', 'test', 'promote', 'run', 'agentrun', 'rollback'].includes(a)) {
        const tool = id === 'new' ? val('toolId') : id;
        if (['save', 'test', 'promote'].includes(a)) await api('tools/save', {
            id: tool,
            draft: {
                code: val('code'),
                ...($('expected')?{expected:JSON.parse(val('expected'))}:{}),
                input_schema: JSON.parse(val('inputSchema')),
                output_schema: JSON.parse(val('outputSchema')),
                sample: JSON.parse(val('sample')),
                network: $('network').checked,
                sensitive: $('sensitive').checked,
                spec: collectSpec('toolSpec', JSON.parse(val('inputSchema')), JSON.parse(val('outputSchema'))),
                workflow: readWorkflow()
            }
        });
        if (a === 'promote') await api('tools/promote', {
            id: tool
        });
        if (a === 'rollback') await api('tools/rollback', {
            id: tool,
            v: val('version')
        });
        if (['test', 'run', 'agentrun'].includes(a)) {
            const r = await api('runs', {
                tool,
                v: a === 'test' ? 0 : Number(val('version')),
                input: a === 'test' ? JSON.parse(val('sample')) : readPayload(),
                via: a === 'agentrun' ? 'model' : 'direct'
            }, {
                'Idempotency-Key': crypto.randomUUID()
            });
            location.hash = 'runs/' + r.id;
            return
        }
        location.hash = 'tools/' + tool;
    } else if (a === 'suite') {
        await api('suites', {
            id: val('suiteName'),
            cases: JSON.parse(val('cases'))
        })
    } else if (a === 'evaluate') {
        const [suite, v] = val('suite').split('/');
        await api('models/evaluate', {
            model: id,
            suite,
            revision: Number(v)
        })
    } else if (a === 'register') {
        notice('Verifying model files…');
        await api('models/register', {
            id: val('artifactId'),
            file: val('artifactPath')
        })
    } else if (a === 'note') {
        await api('models/note', {
            model: id,
            note: val('note')
        })
    } else if (a === 'cancel' || a === 'retry') {
        if (a==='retry' && !confirm('Retry the same version and input? Any side effects may repeat.')) return;
        const r = await api('runs/' + a, {
            id
        });
        if (r.id) location.hash = 'runs/' + r.id
    } else if (a.startsWith('qcancel/')) await api('queue/cancel', {
        id: a.split('/')[1]
    });
    else if (a === 'preview' || a === 'schedule') {
        const originHash = location.hash;
        const [tool, v] = val('target').split('/');
        const data = {
            id: id === 'new' ? undefined : id,
            tool,
            v: Number(v),
            time: val('clock'),
            zone: val('zone'),
            input: readPayload(),
            enabled: $('enabled').checked,
            missed: $('catchup').checked ? 'once' : 'skip'
        };
        if (a==='preview') return $('clock').onchange();
        const preview = await api('schedules/preview', {time:data.time, zone:data.zone});
        if (location.hash !== originHash || !kiAuth.authenticated) return;
        const next = data.enabled ? 'Next run · '+date(preview.due) : 'Paused · no runs until resumed';
        if (!confirm('Save '+tool+' v'+v+'? '+next)) return;
        const r = await api('schedules', data);
        location.hash = 'schedules/' + r.id;
    }
    await render();
}

function failure(e) {
    $('connection').textContent = 'Last update unavailable';
    notice(e.message)
}
document.addEventListener('click', e => {
    const port=e.target.closest('.wf-port');
    if(port){
        if(port.dataset.port==='out'){pendingWorkflowSource=port.dataset.node;notice('Select a destination input port');return}
        if(pendingWorkflowSource){syncWorkflowDom();const edge={from:pendingWorkflowSource,to:port.dataset.node,when:'always'};if(!editingWorkflow.edges.some(x=>x.from===edge.from&&x.to===edge.to)){editingWorkflow.edges.push(edge);drawWorkflow()}pendingWorkflowSource=null;return}
    }
    const b = e.target.closest('[data-act]');
    if (b) {
        b.disabled = true;
        handle(b.dataset.act).catch(failure).finally(() => {
            if (b.closest('#ocRequests') || b.id === 'ocCancel') {
                if (b.isConnected && openCodeSession?.current()) sessionControls(openCodeSession);
            } else b.disabled = false;
        });
    }
});
document.addEventListener('change', e => {
    if (e.target.id === 'manual-project') {
        location.hash = 'about/directories' + (e.target.value ? '/' + encodeURIComponent(e.target.value) : '');
    }
    if (e.target.id === 'ocAgent') sessionStorage.setItem('kiOpenCodeAgent:' + path()[2], e.target.value);
    if (e.target.id === 'auto') handle('auto').catch(failure);
    if (e.target.id === 'workflowMode' && editingWorkflow) editingWorkflow.mode=e.target.checked?'graph':'code';
    if (e.target.matches('[data-edge]')) syncWorkflowDom();
});
document.addEventListener('keydown', e => {
    if (e.target.matches('.wf-title') && editingWorkflow && e.key.startsWith('Arrow')) {
        const node = editingWorkflow.nodes.find(n=>n.id===e.target.dataset.drag);
        if (!node) return;
        e.preventDefault();
        node.x=Math.max(0,node.x+(e.key==='ArrowRight'?10:e.key==='ArrowLeft'?-10:0));
        node.y=Math.max(0,node.y+(e.key==='ArrowDown'?10:e.key==='ArrowUp'?-10:0));
        Object.assign(e.target.parentNode.style,{left:node.x+'px',top:node.y+'px'});
        drawWorkflow();
    }
    if (e.target.id === 'ocPrompt' && e.key === 'Enter' && (e.metaKey || e.ctrlKey) && !e.isComposing) {
        e.preventDefault();
        if (!e.repeat && !$('ocSend').disabled) $('ocComposer').requestSubmit();
    }
});
document.addEventListener('submit', e => {
    const form = e.target;
    if (form.id === 'kiUnlock') {
        e.preventDefault();
        kiAuth.unlock(val('key')).then(render).catch(failure);
    } else if (form.id === 'ocFolder') {
        e.preventDefault();
        const folder = val('ocProject').trim();
        if (folder) openCodeBrowseFolder(folder, true).catch(failure);
    } else if (form.id === 'ocComposer') {
        e.preventDefault();
        const send = $('ocSend');
        if (send.disabled || !val('ocPrompt').trim()) return;
        handle('oc/prompt').catch(failure);
    }
});
document.addEventListener('pointerdown',e=>{const title=e.target.closest('[data-drag]');if(title&&!e.target.closest('button'))draggingWorkflowNode={id:title.dataset.drag,dx:e.clientX,dy:e.clientY};});
document.addEventListener('pointermove',e=>{if(!draggingWorkflowNode||!editingWorkflow)return;const node=editingWorkflow.nodes.find(n=>n.id===draggingWorkflowNode.id);if(!node)return;const dx=e.clientX-draggingWorkflowNode.dx,dy=e.clientY-draggingWorkflowNode.dy;node.x=Math.max(0,Math.round(node.x+dx));node.y=Math.max(0,Math.round(node.y+dy));draggingWorkflowNode.dx=e.clientX;draggingWorkflowNode.dy=e.clientY;const el=document.querySelector('.wf-node[data-wfnode="'+CSS.escape(node.id)+'"]');if(el){el.style.left=node.x+'px';el.style.top=node.y+'px';}drawWorkflow();});
document.addEventListener('pointerup',()=>draggingWorkflowNode=null);
// Store only navigation metadata. In particular, never serialize form inputs.
history.scrollRestoration = 'manual';
document.addEventListener('click', event => {
    const anchor = event.target.closest('a[href^="#"]');
    if (!anchor || event.defaultPrevented) return;
    const entry = {y:scrollY, focus:anchor.hash};
    if (anchor.dataset.focusKey) entry.focusKey = anchor.dataset.focusKey;
    history.replaceState(entry, '');
});
window.addEventListener('hashchange', async () => {
    const target = location.hash, back = history.state;
    try {
        await render();
        if (target !== location.hash) return;
        // A destination can have several links. The original may disappear on refresh.
        const links = back?.focus ? Array.from($('app').querySelectorAll('a')).filter(a => a.hash === back.focus) : [];
        const focus = (back?.focusKey && links.find(a => a.dataset.focusKey === back.focusKey)) || links[0];
        const heading = $('app').querySelector('h1');
        if (heading) heading.tabIndex = -1;
        (focus || heading)?.focus({preventScroll:true});
        scrollTo(0,back?.y || 0);
    } catch (error) { failure(error); }
});
kiAuth.prepare().then(render).catch(failure);
setInterval(() => {
    const [p, id] = path();
    if (!p || p === 'models' || p === 'evaluations' || p === 'inference' || p === 'specs' || p === 'about' || !kiAuth.authenticated || document.hidden || document.activeElement?.matches('input,select,textarea,button,#app a') || $('app').querySelector('details[open]')) return;
    if (p === 'runs' || (p === 'services' && id === 'savour' && state?.savour?.state === 'starting') ||
        (!id && !['builder', 'serviceBuilder'].includes(p))) render().catch(failure)
}, 3500);
