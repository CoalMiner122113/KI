'use strict';

function toolLibrary(versions) {
    return '<div class="ki-bar">' + link('specs/new/component=tool','Draft a tool in Specs →') + '</div>' +
        sec('Tool library',state.tools.map(tool=>{
            const active = versions.find(v=>v.id===tool.id && v.active);
            const latest = state.runs.find(r=>r.tool===tool.id && r.v===tool.active);
            return row(link('tools/'+tool.id,tool.id) + ' ' + badge(active ? 'v'+active.v : 'Draft') +
                '<br><small>'+esc(active?.purpose)+'</small>',latest ? link('runs/'+latest.id,latest.state) : '');
        }).join('') || empty('No tools yet.'));
}

// Use one editor for published runs and scheduled jobs. Switching representations
// parses the current input first, leaving the original text intact on error.
function payloadFields(schema, value) {
    if (!value || Array.isArray(value) || typeof value!=='object') return '';
    const props = schema?.properties || {};
    return [...new Set([...Object.keys(props),...Object.keys(value)])].map(key=>{
        const field = Object.hasOwn(props,key) ? props[key] : {};
        const raw = field.type !== 'string';
        const present = Object.hasOwn(value,key);
        const attrs=' data-field="'+esc(key)+'" data-raw="'+raw+'" data-present="'+present+'"';
        const content=esc(present ? (raw ? JSON.stringify(value[key]) : value[key]) : '');
        const multiline=!raw;
        return '<label>'+esc(key)+' <small>'+esc(field.type || 'JSON')+
            (schema?.required?.includes(key) ? ' · required' : '')+'</small>'+
            (multiline ? '<textarea'+attrs+'>\n'+content+'</textarea>' :
                '<input'+attrs+' value="'+content+'">')+'</label>';
    }).join('');
}
function payloadEditor(definition, value) {
    const fields = payloadFields(definition.input_schema?.properties ? definition.input_schema : definition.spec?.inputs, value);
    return '<div id="payload">'+(fields ? '<div id="fields">'+fields+'</div>' : '')+
        '<div id="raw-input" '+(fields ? 'hidden' : '')+'>'+input('Input · JSON','args',pretty(value),true)+'</div>'+
        (fields ? '<button type="button" id="toggle-json">Edit JSON</button>' : '')+
        '<p role="alert" id="input-error"></p></div>';
}
function readPayload() {
    try {
        const result = !$('raw-input').hidden ? JSON.parse(val('args')) :
            Object.fromEntries([...$('fields').querySelectorAll('[data-field]')].flatMap(field=>{
                if (!field.value && field.dataset.present === 'false') return [];
                try {
                    return [[field.dataset.field, field.dataset.raw === 'true' ? JSON.parse(field.value) : field.value]];
                } catch { throw Error('Enter valid JSON for '+field.dataset.field); }
            }));
        $('input-error').textContent='';
        return result;
    } catch (error) {
        $('input-error').textContent=error.message;
        throw error;
    }
}
function wirePayload(definition) {
    const toggle = $('toggle-json');
    if (!toggle) return;
    toggle.onclick = ()=>{
        let data;
        try { data=readPayload(); } catch { return; }
        const raw = $('raw-input').hidden;
        if (raw) $('args').value=pretty(data);
        else {
            const fields = payloadFields(definition.input_schema?.properties ? definition.input_schema : definition.spec?.inputs,data);
            if (!fields) { $('input-error').textContent='Use a JSON object to edit fields.'; return; }
            $('fields').innerHTML=fields;
        }
        $('raw-input').hidden=!raw;
        $('fields').hidden=raw;
        toggle.textContent=raw ? 'Edit fields' : 'Edit JSON';
    };
}

function toolPanels(tool, active, panels) {
    const names = Object.keys(panels);
    return '<div class="ki-bar">'+
        '<div class="ki-views" id="tool-tabs">'+names.map((name,i)=>
            '<button data-panel="'+name+'" aria-pressed="'+(i===0)+'">'+name+'</button>').join('')+'</div>'+
        (active ? '<label>Published version <select id="version">'+tool.versions.map(v=>
            '<option value="'+v+'" '+(v===active?'selected':'')+'>v'+v+(v===active?' · active':'')+'</option>').join('')+'</select></label>' : '')+
        '</div>'+names.map((name,i)=>'<div data-pane="'+name+'" '+(i?'hidden':'')+'>'+panels[name]+'</div>').join('');
}
async function publishPanel(id,version,initial) {
    const target=$('published');
    target.innerHTML=empty('Reading version…');
    const definition=initial || await api('tools/'+id+'/'+version);
    if (target!==$('published') || +val('version')!==version) return;
    const spec=definition.spec || {};
    target.innerHTML='<div class="ki-columns"><section><small class="ki-kicker">Published · v'+version+
        '</small><h2>'+esc(spec.name || id)+'</h2><p>'+esc(spec.purpose)+'</p>'+
        payloadEditor(definition,definition.sample ?? {})+
        actions(btn('Run tool','run',true),btn('Run through model','agentrun'))+'</section>'+
        '<section><h2>Before running</h2>'+row('Network',definition.network?'Allowed':'Off')+
        row('Side effects',esc(spec.side_effects || 'Not specified'))+
        row('Permissions',esc(spec.permissions?.join(', ') || 'None declared'))+
        (definition.sensitive ? '<p>Inputs and results stay in memory.</p>' : '')+
        '<p>'+link('schedules/new?'+new URLSearchParams({tool:id,v:version}),'Schedule this version →')+'</p>'+
        link('runs?'+new URLSearchParams({tool:id,v:version}),'View runs →')+'</section></div>';
    wirePayload(definition);
}
function compareAccess(published) {
    const before = published?.spec?.permissions || [];
    let after;
    try { after = JSON.parse(val('toolSpecPermissions')); } catch { /* checked below */ }
    if (!Array.isArray(after) || !after.every(value => typeof value === 'string')) {
        $('grant-diff').textContent='Enter a JSON array of permission names.';
        return;
    }
    const changes = [
        ...after.filter(value=>!before.includes(value)).map(value=>'Grant '+value),
        ...before.filter(value=>!after.includes(value)).map(value=>'Remove '+value)
    ];
    if (Boolean(published?.network) !== $('network').checked)
        changes.push($('network').checked ? 'Allow outbound network' : 'Disable outbound network');
    if (Boolean(published?.sensitive) !== $('sensitive').checked)
        changes.push($('sensitive').checked ? 'Keep payloads in memory' : 'Store payloads on disk');
    $('grant-diff').textContent=changes.join(' · ') || 'No access changes';
}

function wireTool(id,definition) {
    for (const key of ['toolSpecPermissions','network','sensitive']) $(key).oninput=()=>compareAccess(definition);
    compareAccess(definition);
    $('tool-tabs').onclick=event=>{
        const panel=event.target.dataset.panel;
        if (!panel) return;
        for (const button of $('tool-tabs').children) button.setAttribute('aria-pressed',button===event.target);
        for (const pane of document.querySelectorAll('[data-pane]')) pane.hidden=pane.dataset.pane!==panel;
        drawWorkflow();
    };
    if (!$('version')) return;
    $('version').onchange=()=>publishPanel(id,+val('version')).catch(failure);
    publishPanel(id,+val('version'),definition).catch(failure);
}
function scheduleList() {
    const enabled=routeOptions().get('view')==='enabled';
    const list=state.schedules.filter(s=>!enabled || s.definition.enabled!==false);
    return '<div class="ki-bar">'+views([['schedules','All'],['schedules?view=enabled','Enabled']],
        enabled?'schedules?view=enabled':'schedules')+btn('Create schedule','newschedule',true)+'</div>'+
        sec('Scheduled tasks',scheduleRows(list));
}
async function scheduleEditor(selected) {
    const query=routeOptions(), d=selected?.definition;
    const versions=await api('tool-library');
    const target=d?.tool || query.get('tool');
    const v=d?.v || Number(query.get('v'));
    const item=target ? versions.find(t=>t.id===target && t.v===v) : versions.find(t=>t.active);
    if (!item) return {body:empty('The published version is unavailable.') + link('tools','Browse tools')};
    const options=versions.map(t=>'<option value="'+esc(t.id)+'/'+t.v+'" '+(item===t?'selected':'')+'>'+
        esc(t.id)+' · v'+t.v+(t.active?' · active':'')+'</option>').join('');
    const definition=await api('tools/'+item.id+'/'+item.v);
    const previous=selected && state.runs.find(r=>r.origin===selected.id);
    const body='<div class="ki-columns">'+sec('Daily task','<label>Published tool version<select id="target">'+options+'</select></label>'+
        input('Local time · HH:MM','clock',d?.time || '09:00')+input('Time zone','zone',d?.zone || Intl.DateTimeFormat().resolvedOptions().timeZone)+
        '<div id="schedule-payload">'+payloadEditor(definition,d?d.input:definition.sample ?? {})+'</div>'+
        check('Enabled','enabled',d?.enabled!==false)+check('Run once after missed occurrences','catchup',d?.missed!=='skip')+
        '<small>Leave unchecked to skip missed times.</small>'+
        actions(btn('Preview next run','preview'),btn('Save schedule','schedule',true)))+
        sec('Next occurrences','<div id="occurrences" role="status"></div><p>Missing local times are skipped. Repeated times run at the first occurrence.</p>'+
            (selected ? row('Combined pending occurrences',esc(selected.pending)) : '')+
            (previous ? link('runs/'+previous.id,'Last run · '+previous.state) : ''))+'</div>';
    return {body,definition};
}
function showSchedule(preview,data) {
    const fmt=new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',
        timeZone:data.zone,timeZoneName:'short'});
    $('occurrences').innerHTML='<p class="ki-kicker">'+(data.enabled?'Daily':'If resumed')+' · '+esc(data.zone)+'</p>'+
        preview.occurrences.map(t=>row(esc(fmt.format(t*1000)),'<small>Local · '+esc(date(t))+'</small>')).join('')+
        '<p>'+ (data.missed==='skip'?'Skip missed times':'Combine missed times into one run')+'</p>';
}
function wireSchedule(definition) {
    const panel=$('occurrences');
    wirePayload(definition);
    const refresh=async()=>{
        const data={time:val('clock'),zone:val('zone'),enabled:$('enabled').checked,missed:$('catchup').checked?'once':'skip'};
        const seq=panel.dataset.seq=String(Number(panel.dataset.seq || 0)+1);
        try {
            const next=await api('schedules/preview',{time:data.time,zone:data.zone});
            if (panel===$('occurrences') && panel.dataset.seq===seq) showSchedule(next,data);
        } catch(error) { if (panel.dataset.seq===seq) panel.textContent=error.message; }
    };
    for (const key of ['clock','zone','enabled','catchup']) $(key).onchange=refresh;
    refresh();
    $('target').onchange=async event=>{
        const target=event.target, key=target.value, holder=$('schedule-payload');
        holder.innerHTML=empty('Reading input contract…');
        try {
            const next=await api('tools/'+key);
            if (key!==target.value || target!==$('target')) return;
            holder.innerHTML=payloadEditor(next,next.sample ?? {});
            wirePayload(next);
        } catch(error) { if (key===target.value) holder.textContent=error.message; }
    };
}
function runFilters() {
    const params=routeOptions();
    const choicesFor=key=>[...state.runs.map(r=>String(r[key])),...(params.get(key)?[params.get(key)]:[])];
    const filters=[['filter','Filter by status',['queued','running','completed','failed','interrupted','cancelled','timed-out']],
        ['tool','Tool',choicesFor('tool')],['v','Version',choicesFor('v')],
        ['origin','Origin',['Manual','Scheduled','Other']]];
    return '<div class="ki-filters">'+filters.map(([id,name,choices])=>'<label>'+name+'<select id="'+id+'"><option value="">All</option>'+
        [...new Set(choices)].map(value=>'<option '+(params.get(id)===value?'selected':'')+'>'+esc(value)+'</option>').join('')+
        '</select></label>').join('')+'<label>On date<input type="date" id="on" value="'+esc(params.get('on'))+'"></label></div>'+
        '<div id="history"></div>';
}
function runOrigin(r) {
    return state.schedules.some(s=>s.id===r.origin)?'Scheduled':r.origin==='manual'?'Manual':'Other';
}
function wireHistory() {
    const filters=document.querySelector('.ki-filters');
    function refresh() {
        const rows=state.runs.filter(r=>
            (!val('filter') || r.state===val('filter')) && (!val('tool') || r.tool===val('tool')) &&
            (!val('v') || String(r.v)===val('v')) && (!val('origin') || runOrigin(r)===val('origin')) &&
            (!val('on') || new Date(r.created*1000).toDateString()===new Date(val('on')+'T00:00:00').toDateString()));
        $('history').innerHTML=runRows(rows);
    }
    filters.onchange=()=>{
        const params=new URLSearchParams();
        for (const el of filters.querySelectorAll('select,input')) if (el.value) params.set(el.id,el.value);
        history.replaceState(null,'','#runs'+(params.size?'?'+params:''));
        refresh();
    };
    refresh();
}
