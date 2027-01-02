'use strict';

const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const paths = {
    back:'M20 12H4m7-7-7 7 7 7',
    box:'m12 2 10 5v10l-10 5-10-5V7zM2 7l10 5 10-5M12 12v10M7 4.5l10 5',
    plus:'M12 5v14M5 12h14',
    people:'M2 20v-2a6 5 0 0 1 12 0v2M8 4a3.5 3.5 0 1 1 0 7 3.5 3.5 0 1 1 0-7M16 4a3.5 3.5 0 0 1 0 7m2 3q4 1 4 6',
    download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
    spark:'m10 4 2.3 7L19 13l-6.7 2L10 22l-2.3-7L1 13l6.7-2ZM19 2v6m-3-3h6',
    search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5',
    refresh:'M20 10a8 8 0 1 0-1 6m1-12v6h-6',
    close:'M6 6l12 12M18 6 6 18',
    pantry:'M5 3h14v4H5zM7 7q0 3-2 4v9q0 1 2 1h10q2 0 2-1v-9q-2-1-2-4M9 14h6',
    wardrobe:'M10 6a2 2 0 1 1 3 2l-1 1v2L2 17v2h20v-2l-10-6',
    low:'M2 4h3l3 12h11l3-9H6M9 20h1m7 0h1',
    dates:'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16m-11 5h3',
    check:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM8 12l3 3 5-6',
    private:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3'
};
const icon = (key, size=18) => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[key]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(el => el.outerHTML = icon(el.dataset.icon));
const inventoryIcon = name => name === 'Pantry' ? 'pantry' : name === 'Wardrobe' ? 'wardrobe' : 'box';
const sheet = $('sheet');
const dateLabel = date => date.toLocaleDateString(undefined, {month:'short', day:'numeric', year:'numeric'});
const filterNames = {all:'All items',low:'Restock',dates:'Expiry alerts',check:'Check count'};
const matches = (item, key) => key === 'all' || (key === 'dates'
    ? item.flags.includes('soon') || item.flags.includes('expired') : item.flags.includes(key));

let state, current, filter = 'all', timer, generation = 0;
function notice(message) {
    clearTimeout(timer);
    $('notice').textContent = message;
    timer = setTimeout(() => $('notice').textContent = '', 5000);
}

function locked() {
    generation++;
    sheet.close();
    $('content').replaceChildren();
    $('workspace').hidden = $('lock').hidden = true;
    $('signIn').hidden = false;
    $('items').replaceChildren();
    $('collections').replaceChildren();
    $('filters').replaceChildren();
    $('privacy').replaceChildren();
    $('notice').textContent = $('sheetTitle').textContent = $('error').textContent = '';
    $('search').value = $('title').textContent = '';
    state = current = null;
    $('key').focus();
}

async function api(route, data) {
    const session = generation;
    const response = await fetch('/api/v1/inventory/' + route, data ? {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
    } : {});
    if (session !== generation) throw Error('Unlock KI to continue.');
    if (response.status === 401) locked();
    if (!response.ok) {
        const body = await response.json();
        throw Error(body.error || 'Inventory request failed.');
    }
    const result = await (route === 'export' ? response.blob() : response.json());
    if (session !== generation) throw Error('Unlock KI to continue.');
    return result;
}

function on(el, event, fn) {
    el['on' + event] = async e => {
        if (event === 'submit') e.preventDefault();
        const trigger = e.submitter || el;
        if (trigger.disabled) return;
        trigger.disabled = true;
        $('error').textContent = '';
        try {
            await fn(e);
        } catch (error) {
            const message = error.name === 'TypeError' ? 'Could not reach KI. Refresh to check the latest changes.' : error.message;
            if (sheet.open) $('error').textContent = message;
            else notice(message);
        } finally {
            trigger.disabled = false;
        }
    };
}
const click = (id, fn) => on($(id), 'click', fn);
function modal(title, html) {
    $('sheetTitle').textContent = title;
    $('content').innerHTML = html;
    $('error').textContent = '';
    if (!sheet.open) sheet.showModal();
    sheet.scrollTop = 0;
    $('content').querySelector('[autofocus]')?.focus();
}
$('close').onclick = () => sheet.close();
sheet.onclose = () => { if (!sheet.open) $('content').replaceChildren(); };

function selectInventory(entry) {
    current = entry;
    filter = 'all';
    $('search').value = '';
    $('sort').value = 'name';
    render();
}
function accept(next, selectLast=false) {
    state = next;
    state.refreshed = new Date().toLocaleTimeString([], {hour:'numeric',minute:'2-digit'});
    $('workspace').hidden = $('lock').hidden = false;
    $('signIn').hidden = true;
    if (selectLast) return selectInventory(state.inventories.at(-1));
    current = state.inventories.find(i => i.id === current?.id) || state.inventories[0];
    render();
}
async function refresh() {
    accept(await api('snapshot'));
}
function render() {
    $('collections').innerHTML = state.inventories.map(i =>
        `<button data-id="${i.id}" ${i.id === current.id ? 'aria-current="page"' : ''}>${icon(inventoryIcon(i.name))}${esc(i.name)}<small>${i.items.length}</small></button>`
    ).join('');
    $('collections').querySelectorAll('button').forEach(b => b.onclick = () =>
        selectInventory(state.inventories.find(i => i.id === b.dataset.id)));
    $('title').textContent = current.name;
    const visibility = current.shared ? icon('people',15)+' Shared with partner' : icon('private',15)+' Private';
    $('privacy').innerHTML = visibility + ' · Updated ' + esc(state.refreshed);
    $('filters').innerHTML = Object.entries(filterNames).map(([key, name]) =>
        `<button data-filter="${key}" aria-pressed="${filter === key}"><span>${name}</span>${icon(key === 'all' ? 'box' : key)}
            <strong>${current.items.filter(i => matches(i, key)).length}</strong></button>`).join('');
    $('filters').querySelectorAll('button').forEach(b => b.onclick = () => {
        filter = b.dataset.filter;
        $('filters').querySelectorAll('button').forEach(el => el.setAttribute('aria-pressed', el === b));
        renderItems();
    });
    renderItems();
}

function renderItems() {
    const query = $('search').value.trim().toLocaleLowerCase();
    const items = current.items.filter(i => matches(i, filter) &&
        [i.name, i.location, i.unit, i.notes].some(s => s.toLocaleLowerCase().includes(query)));
    const key = $('sort').value;
    items.sort((a,b) => {
        if (key === 'confirmed') return (a.confirmed || 0) - (b.confirmed || 0);
        return (a[key] || '\uffff').localeCompare(b[key] || '\uffff', undefined, {numeric:true,sensitivity:'base'});
    });
    if (!items.length) {
        const empty = !current.items.length;
        const hint = current.name === 'Pantry' ? 'Add a staple and set a minimum to see when to restock.' :
            current.name === 'Wardrobe' ? 'Add a piece and use notes for size, color or care instructions.' :
            'Start with an item, a quantity and where you keep it.';
        $('items').innerHTML = `<div class="empty">${$('emptyArt').innerHTML}
            <h2>${empty ? 'No items yet' : 'No matching items'}</h2>
            <p>${empty ? hint : 'Try another search or show all items.'}</p>
            <button id="first">${empty ? 'Add first item' : 'Show all items'}</button></div>`;
        $('first').onclick = () => empty ? edit() : selectInventory(current);
        return;
    }
    $('items').innerHTML = '<div class="row heading"><span>Item &amp; location</span><span>On hand</span><span>Expiry</span><span>Last checked</span><span></span></div>' +
        items.map(i => `<div class="row">
            <div class="identity"><button class="name" data-edit="${i.id}" title="Edit item">${esc(i.name)}</button>
            <small>${esc(i.location)}</small></div>
            <div><strong>${i.quantity}</strong> ${esc(i.unit)}
            ${i.flags.includes('low') ? '<small class="flag low">Restock</small>' : ''}
            ${i.minimum != null ? '<small>Min '+i.minimum+'</small>' : ''}</div>
            <div class="date">${i.expires ? dateLabel(new Date(i.expires+'T12:00:00')) : '—'}
            ${i.flags.includes('expired') ? '<small class="flag expired">Expired</small>' :
                i.flags.includes('soon') ? '<small class="flag soon">Due soon</small>' : ''}</div>
            <div class="last">${i.confirmed ? dateLabel(new Date(i.confirmed*1000)) : 'Never'}
            ${i.flags.includes('check') ? '<small class="flag">Check count</small>' :
                '<small>'+(i.confirmed_by === 'partner' ? 'Partner' : 'Owner')+'</small>'}</div>
            <button data-confirm="${i.id}" aria-label="Confirm ${esc(i.name)}">${icon('check',16)}Confirm</button>
        </div>`).join('');
    $('items').querySelectorAll('[data-edit]').forEach(b => b.onclick = () => edit(items.find(i => i.id === b.dataset.edit)));
    $('items').querySelectorAll('[data-confirm]').forEach(b => on(b, 'click', async () => {
        const item = items.find(i => i.id === b.dataset.confirm);
        await mutate('confirm', item);
        notice('Confirmed '+item.name+' · '+item.quantity+' '+item.unit);
    }));
}

async function mutate(action, previous, item, request_id=crypto.randomUUID()) {
    const reply = await api('mutate', {action, request_id, inventory_id:current.id,
        item_id:previous?.id, revision:previous?.revision, item});
    accept(reply);
}

function edit(previous) {
    const item = previous || {quantity:1};
    const field = (name, label, attrs) => `<label>${label}<input name="${name}" ${attrs} value="${esc(item[name])}"></label>`;
    const numeric = 'type="number" min="0" max="1000000000" step="any"';
    modal(previous ? 'Edit item' : 'Add item', `<form id="edit">
        ${field('name','Item name','required autofocus maxlength="120"')}
        <div class="cols">${field('quantity','Quantity',numeric+' required')}${field('unit','Unit','maxlength="32" placeholder="kg, cans, pairs"')}</div>
        ${field('location','Location','maxlength="120" placeholder="Shelf, drawer or room"')}
        <div class="cols">${field('minimum','Restock below',numeric)}${field('expires','Expiry date','type="date"')}</div>
        <label>Notes<textarea name="notes" rows="3" maxlength="2000">${esc(item.notes)}</textarea></label>
        <p class="hint">${previous ? 'Saving an edit clears the previous check. Confirm after counting.' : 'Only the item name and quantity are required.'}</p>
        <div class="actions">${previous ? '<button type="button" id="remove" class="danger quiet">Remove</button>' : ''}
        <button class="primary">${previous ? 'Save changes' : 'Save item'}</button></div>
    </form>`);
    let last, request;
    on($('edit'), 'submit', async () => {
        const values = Object.fromEntries(new FormData($('edit')));
        values.quantity = Number(values.quantity);
        values.minimum = values.minimum === '' ? null : Number(values.minimum);
        values.expires ||= null;
        const body = JSON.stringify(values);
        if (last !== body) request = crypto.randomUUID();
        last = body;
        await mutate(previous ? 'edit' : 'add', previous, values, request);
        sheet.close();
        selectInventory(current);
        notice('Saved '+values.name);
    });
    if (previous) click('remove', async () => {
        if (!confirm('Remove '+item.name+' from '+current.name+'?')) return;
        await mutate('remove', previous);
        sheet.close();
        notice('Removed '+item.name);
    });
}

function create() {
    modal('New inventory', `<form id="newInventory">
        <label>Inventory name<input name="name" maxlength="80" placeholder="Furniture, Electronics…" required autofocus></label>
        <p class="hint">New inventories are private until you share them.</p>
        <div class="actions"><button class="primary">Create inventory</button></div></form>`);
    on($('newInventory'), 'submit', async () => {
        accept(await api('create', {name:new FormData($('newInventory')).get('name')}), true);
        sheet.close();
    });
}

function access(token, enrolled) {
    const partner = state.devices.find(d => d.role === 'partner' && d.expires*1000 > Date.now());
    const canEnroll = state.host && state.port;
    const phones = ['owner','partner'].map(role => {
        const device = state.devices.find(d => d.role === role);
        const active = device && device.expires*1000 > Date.now();
        return `<div class="phone"><div><h3>${role === 'owner' ? 'Your iPhone' : 'Partner’s iPhone'}</h3>
            <small>${active ? 'Expires '+dateLabel(new Date(device.expires*1000)) : device ? 'Expired' : 'Not connected'}</small></div>
            ${active || canEnroll ? `<button id="${role}" data-action="${active ? 'revoke' : 'enroll'}">${active ? 'Revoke' : 'Enroll'}</button>` : ''}</div>`;
    }).join('');
    modal('Sharing & iPhone', `<div class="stack">
        ${token ? `<div class="token"><strong>${enrolled === 'partner' ? 'Partner' : 'Owner'} token</strong>
            <code>${esc(token)}</code><button id="copy">Copy token</button>
            <small>Shown once. Enter this on the intended phone before continuing.</small></div>` : ''}
        <p class="hint">${canEnroll ? 'Connect Inventory Companion to <strong>https://'+esc(state.host)+'</strong> with a separate token for each phone.' :
            'Set the Mac hostname in <a href="/creator/#companion">Creator’s iPhone setup</a> and enable the KI device listener to enroll a phone.'}</p>
        <p class="hint">Your phone has access to all inventories. Your partner can view, add, edit and confirm items only in the inventories you select.</p>
        ${phones}
        ${partner ? '<strong>Share with partner</strong>' + state.inventories.map(i =>
            `<label class="share"><input type="checkbox" data-share="${i.id}" ${i.shared ? 'checked' : ''}>${esc(i.name)}</label>`
        ).join('') : ''}
        <small>Revoking access blocks future updates. Offline copies may remain on the phone until it reconnects.</small>
    </div>`);
    if (token) click('copy', async () => {
        await navigator.clipboard.writeText(token);
        $('copy').textContent = 'Copied';
    });
    for (const role of ['owner','partner']) {
        if (!$(role)) continue;
        click(role, async () => {
            const action = $(role).dataset.action;
            if (action === 'revoke' && !confirm('Revoke this '+role+' token and its access?')) return;
            const device_id = state.devices.find(d => d.role === role)?.id;
            const next = await api('access', {action, role, device_id});
            const secret = next.token;
            delete next.token;
            accept(next);
            if (sheet.open && $('content').querySelector('.phone')) access(secret, role);
        });
    }
    document.querySelectorAll('[data-share]').forEach(input => on(input, 'change', async () => {
        try {
            accept(await api('access', {action:'share', role:'partner', device_id:partner.id,
                inventory_id:input.dataset.share, shared:input.checked}));
        } catch (error) {
            input.checked = !input.checked;
            throw error;
        }
    }));
}

function ask() {
    const source = current;
    modal('Ask KI about '+source.name, `<form id="question">
        <label>What would you like to know or change?
        <textarea name="question" rows="3" maxlength="1200" required autofocus placeholder="What should I restock?"></textarea></label>
        <p class="hint">Your local KI model sees only this inventory. Review each proposed count or minimum before saving.</p>
        <div class="actions"><button class="primary">Ask KI</button></div>
        <div class="stack" id="response" aria-live="polite"></div>
    </form>`);
    const panel = $('response');
    on($('question'), 'submit', async () => {
        const question = new FormData($('question')).get('question');
        panel.textContent = 'Checking '+source.name+'…';
        let reply;
        try {
            reply = await api('ask', {inventory_id:source.id, question});
        } finally {
            panel.replaceChildren();
        }
        if (!panel.isConnected) return;
        panel.innerHTML = `<p class="answer">${esc(reply.answer)}</p>`;
        for (const proposal of reply.suggestions) {
            const original = current.items.find(i => i.id === proposal.item_id);
            if (!original || original.revision !== proposal.revision) {
                panel.insertAdjacentHTML('beforeend', '<p>Item changed. Refresh and ask again.</p>');
                continue;
            }
            const {name, quantity, unit, location, notes, minimum, expires} = original;
            const item = {name, quantity, unit, location, notes, minimum, expires, [proposal.field]:proposal.value};
            const block = document.createElement('div');
            block.className = 'proposal';
            block.innerHTML = `<strong>${esc(name)} ${location ? '· '+esc(location) : ''}</strong>
                <p>${proposal.field === 'quantity' ? 'Quantity' : 'Minimum'} ${original[proposal.field] ?? 'unset'} → ${proposal.value} ${esc(unit)}</p>
                <div class="actions"><button type="button">Dismiss</button><button type="button" class="primary">Apply change</button></div>`;
            panel.append(block);
            block.querySelector('button').onclick = () => block.remove();
            const request = crypto.randomUUID();
            on(block.querySelector('.primary'), 'click', async () => {
                await mutate('edit', original, item, request);
                block.textContent = 'Saved '+name;
                $('error').textContent = '';
            });
        }
    });
}

async function download() {
    const {id,name} = current;
    const file = await api('export', {inventory_id:id});
    const a = document.createElement('a');
    a.download = name.replace(/[^\p{L}\p{N} _-]/gu, '_') + '.xlsx';
    a.href = URL.createObjectURL(file);
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
$('search').oninput = $('sort').onchange = renderItems;
click('add', () => edit());
click('create', create);
click('access', () => access());
click('ask', ask);
click('refresh', async () => { await refresh(); notice('Up to date'); });
click('export', download);
click('lock', async () => { await kiAuth.lock(); locked(); });
on($('signIn'), 'submit', async () => {
    await kiAuth.unlock($('key').value);
    $('key').value = '';
    await refresh();
});

async function start() {
    await kiAuth.prepare();
    if (kiAuth.authenticated) await refresh();
    else locked();
}
start().catch(error => { locked(); notice(error.message); });
