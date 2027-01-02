'use strict';

// Keep the page links native so open-in-tab, history and keyboard navigation agree.
const areas = [
    ['Workspace', ['overview', 'specs', 'creator']],
    ['Model lab', ['inference', 'models', 'evaluations']],
    ['Automation', ['tools', 'schedules', 'runs']],
    ['System', ['services', 'apps', 'about']]
];
const symbols = {
    overview:'M3 3h7v10H3z M14 3h7v6h-7z M3 17h7v4H3z M14 13h7v8h-7z',
    specs:'M6 3h8l5 5v13H6z M14 3v6h5 M9 13h7m-7 4h5',
    creator:'M3 6h7l2 3h9v11H3z M3 10h18',
    inference:'M2 12h4l3-8 5 16 3-8h5',
    models:'M12 2 2 7l10 5 10-5z M2 12l10 5 10-5 M2 17l10 5 10-5',
    evaluations:'M4 4v16h17 M9 15v-4m5 4V6m5 9V9',
    tools:'M7 4H3v6h6V4z M15 4h6v6h-6z M3 15h6v6H3z M15 18h6m-3-3v6',
    schedules:'M12 3a9 9 0 1 0 .01 0 M12 7v6l4 2',
    runs:'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',
    services:'M3 4h18v6H3z M3 14h18v6H3z M7 7h1m-1 10h1',
    apps:'M2 4h20v13H2z M12 17v4m-4 0h8 M7 8l2 2-2 2m5 0h4',
    about:'M12 3a9 9 0 1 0 .01 0 M12 11v5m0-9v.5'
};
// Move only the horizontal strip. Scrolling an ancestor would compete with
// the route handler's focus and history restoration.
function revealNavigation() {
    const menu = $('navigation');
    const current = menu.querySelector('[aria-current="page"]');
    if (!current || !menu.clientWidth || menu.scrollWidth <= menu.clientWidth) return;
    const left = menu.getBoundingClientRect().left + menu.clientLeft;
    const right = left + menu.clientWidth;
    const link = current.getBoundingClientRect();
    if (link.left < left) menu.scrollLeft += Math.floor(link.left - left);
    else if (link.right > right) menu.scrollLeft += Math.ceil(link.right - right);
}

let navigationRoute;
function navigation(page) {
    const menu = $('navigation');
    if (!menu.children.length) {
        new ResizeObserver(revealNavigation).observe(menu);
        menu.innerHTML = areas.map(([group, keys]) =>
            '<small>' + group + '</small>' + keys.map(key =>
                '<a href="#' + key + '"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="' +
                symbols[key] + '"/></svg>' + esc(nav[key]) + '</a>').join('')).join('');
    }
    for (const anchor of menu.children) {
        if (anchor.hash === '#' + page) anchor.setAttribute('aria-current','page');
        else anchor.removeAttribute('aria-current');
    }
    // A background data refresh must leave a manually scrolled menu alone.
    if (navigationRoute !== location.hash) {
        navigationRoute = location.hash;
        requestAnimationFrame(revealNavigation);
    }
    $('lock').hidden = !kiAuth.authenticated;
}
function views(items, active) {
    return '<div class="ki-views">' + items.map(([id, title]) =>
        '<a href="#' + esc(id) + '"' + (id === active ? ' aria-current="page"' : '') + '>' +
        esc(title) + '</a>').join('') + '</div>';
}
const isRunning = s => ['ready','external'].includes(s.state);
const needsAttention = s => ['failed','conflict','unhealthy'].includes(s.state) ||
    (s.state === 'unavailable' && (s.desired === 'running' || s.last_started || s.adapter === 'managed'));

function overviewPage() {
    const services = serviceStatusItems();
    const issues = services.filter(needsAttention);
    const live = services.filter(isRunning).length;
    const scheduled = state.schedules.filter(s => s.definition.enabled !== false).sort((a,b)=>a.due-b.due);
    const title = issues.length ? issues.length + (issues.length === 1 ? ' service needs attention' : ' services need attention') :
        'No service alerts';
    const named = issues.slice(0, 3);
    const remaining = issues.length - named.length;
    const more = remaining ? ' <a class="ki-more" data-focus-key="overview-more" href="#services?view=attention" aria-label="+' +
        remaining + ' more, view all ' + issues.length + ' services that need attention">+' + remaining + ' more</a>' : '';
    const subtitle = issues.length ? esc(named.map(s=>s.name).join(' · ')) + more :
        'Last checked ' + esc(new Date().toLocaleTimeString());
    const queued = state.queue.filter(i=>i.state!=='running').length;
    const hero = '<div class="ki-health"><a class="ki-gauge" href="#services?view=running" style="--share:' +
        (100*live/services.length) + '%"><strong>' + live + '/' + services.length + '</strong>running</a>' +
        '<div><small>Service health</small><h2>' + title + '</h2><p>' + subtitle + '</p>' +
        (issues.length ? '<a data-focus-key="overview-review" href="#services?view=attention">Review services →</a>' :
            link('services','All services →')) +
        '</div><div class="ki-totals">' + link('runs', queued + ' queued request' + (queued === 1 ? '' : 's')) +
        link('schedules?view=enabled', scheduled.length + ' enabled schedule' + (scheduled.length === 1 ? '' : 's')) + '</div></div>';
    return hero + '<div class="grid">' + sec('Recent runs',runRows(state.runs.slice(0,3)) + link('runs','Run history →')) +
        sec('Upcoming tasks',(scheduled.length ? scheduleRows(scheduled.slice(0,3)) : empty('No enabled schedules.')) +
        link('schedules','All schedules →')) + '</div>' + sec('Services', serviceRows(services)) + endpoint();
}
function ownerLabel(service) {
    if (service.state === 'unregistered') return 'Setup required';
    if (!service.adapter) return 'Runs with KI';
    if (service.state === 'external' || service.ownership === 'reused') return 'External';
    if (service.owned) return 'Managed by KI';
    return service.state === 'stopped' ? 'Stopped' : 'Ownership unverified';
}
function serviceDirectory() {
    const services = serviceStatusItems();
    const options = routeOptions();
    const filter = options.get('view');
    const list = filter === 'running' ? services.filter(isRunning) :
        filter === 'attention' ? services.filter(needsAttention) : services;
    const selected = list.find(s=>s.id === options.get('inspect')) || list.find(needsAttention) || list[0];
    const tabs = views([['services','All'],['services?view=running','Running'],
        ['services?view=attention','Needs attention'],['apps','Development Apps']],
        filter ? 'services?view='+filter : 'services');
    const detail = selected ? '<div class="ki-inspector"><small>Service inspector</small><h2>' +
        esc(selected.name) + '</h2>' + serviceBadge(selected.state) + '<p>' + esc(ownerLabel(selected)) + '</p>' +
        '<p>' + esc(selected.reason || selected.detail || selected.address || '') + '</p>' +
        (selected.reason ? '<p>Check host access and refresh before taking action.</p>' : '') +
        (selected.id === 'creator' ? '<a href="/creator/#/projects">Open Creator →</a>' :
            selected.id === 'inventory' ? '<a href="/inventory/">Open Inventory →</a>' :
            selected.id === 'learning' && !selected.adapter ? '<a href="/learning/">Open Learning →</a>' :
            link('services/'+selected.id,'View details →')) + '</div>' : '';
    return '<div class="ki-bar">' + tabs + link('specs/new/component=service','Create service') +
        '</div>' + sec('Registered services', detail + (list.length ? serviceRows(list,selected) :
            empty('No services match this view.'))) + endpoint();
}
function appDirectory(apps) {
    return views([['services','Services'],['apps','Development Apps']], 'apps') +
        sec('Detected applications', apps.map(app=>'<details class="ki-device"><summary>' +
        esc(app.name) + ' ' + serviceBadge(app.state) + '</summary><p>' +
        esc(app.reason || app.path || 'Path unavailable') + '</p>' +
        (app.pids.length ? '<p>Process IDs · ' + esc(app.pids.join(', ')) + '</p>' : '') +
        link('apps/'+app.id,'Application status →') + '</details>').join(''));
}

function modelActions(model) {
    const preview=model.available ? link('inference?'+new URLSearchParams({model:model.id}),'Preview in Inference') :
        link('models?'+new URLSearchParams({relink:model.id}),'Relink file');
    return actions(preview, link('evaluations/'+model.id,'Evaluations →'));
}
// Keep the original bookmark values separate from the visible labels.
const inventoryLabels = {All:'All models', Available:'File present', Missing:'File missing', Serving:'Serving now'};
function inventoryPage() {
    const params=routeOptions();
    const repair=state.models.find(m=>m.id===params.get('relink'));
    return '<div class="ki-bar inventory-search">'+input('Search models and runtimes','inventory-query',params.get('q') || '')+
        '<label>Show<select id="inventory-state">'+Object.entries(inventoryLabels).map(([value,label])=>
            '<option value="'+value+'"'+(params.get('show')===value?' selected':'')+'>'+label+'</option>'
        ).join('')+'</select></label></div>'+
        '<details class="ki-device" '+(repair?'open':'')+'><summary>Register or relink a model</summary>'+
        input('Model ID','artifactId',repair?.id)+input('GGUF path under /Users/Shared/Models','artifactPath')+
        btn('Verify and register','register',true)+'</details><div id="inventory"></div>';
}
function wireInventory() {
    const query=$('inventory-query'), filter=$('inventory-state');
    function draw() {
        const params=routeOptions();
        if (query.value) params.set('q',query.value); else params.delete('q');
        if (filter.value!=='All') params.set('show',filter.value); else params.delete('show');
        history.replaceState(history.state,'','#models'+(params.size?'?'+params:''));
        const rows=[];
        for (const m of state.models) {
            const runtime=runtimeName(m.runtime);
            const serving=state.service.state==='ready' && state.service.model===m.id;
            const status=m.available ? 'Available' : 'Missing';
            if (!evaluationSearch(query.value,m.id+' '+runtime)) continue;
            if (filter.value!=='All' && !(filter.value==='Serving'?serving:filter.value===status)) continue;
            const installation = m.installed ? 'Runtime installed' : 'Runtime unavailable';
            const activity = serving ? '<strong class="ki-serving">Serving now</strong>' :
                ['ready','stopped'].includes(state.service.state) ? 'Not serving' : 'Serving status unknown';
            rows.push({runtime,html:'<section><div class="ki-bar"><span class="ki-kicker">'+esc(runtime)+'</span>'+
                '<span class="badge">'+inventoryLabels[status]+'</span></div><h2>'+link('models/'+m.id,m.id)+'</h2>'+
                '<small>'+installation+' · '+activity+'</small>'+modelActions(m)+'</section>'});
        }
        rows.sort((a,b)=>a.runtime.localeCompare(b.runtime));
        $('inventory').innerHTML=rows.map(r=>r.html).join('') || empty('No matching models.');
    }
    query.oninput=filter.onchange=draw;
    draw();
}
