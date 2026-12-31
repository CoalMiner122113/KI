'use strict';

const inferenceWorkspace = (() => {
    const runtimes = {ki:'llama.cpp', unsloth:'Unsloth', omlx:'oMLX', lmstudio:'LM Studio', custom:'Custom server'};
    const formats = {opencode:'OpenCode', curl:'cURL', json:'Connection JSON'};

    const unslothDefaults = {context:65536, output:16384, temperature:1, top_p:0.95};
    const managedRuntime = runtime => ['ki','omlx','unsloth'].includes(runtime);
    const availableModels = (snapshot, runtime) => snapshot.models.filter(m =>
        m.available && (m.runtime || 'ki') === runtime);
    function preferred(snapshot, runtime, draft) {
        const ids = availableModels(snapshot, runtime).map(m => m.id);
        const s = snapshot.service;
        return [draft, s.model, s.last_models?.[runtime], s.selected, ids[0]].find(id => ids.includes(id)) || '';
    }

    function defaults(snapshot) {
        const service = snapshot.service;
        const context = Math.max(2, service.active_context || service.context_size || 32768);
        const runtime = snapshot.models.find(m => m.id === (service.model || service.selected))?.runtime || 'ki';
        return {id:crypto.randomUUID(), revision:0, name:'Local inference', runtime,
            model:preferred(snapshot, runtime), context, output:Math.min(4096, context - 1),
            temperature:0.7, top_p:0.95, key_env:'KI_CLIENT_KEY',
            ...(runtime === 'unsloth' ? {...unslothDefaults, context, output:Math.min(unslothDefaults.output,context - 1)} : {})};
    }

    function validate(p) {
        if (!p.name.trim() || !p.model.trim()) return 'Enter a profile name and model identifier.';
        if (!Number.isInteger(p.context) || p.context < 2 || p.context > 2147483647 ||
            !Number.isInteger(p.output) || p.output <= 0 || p.output >= p.context)
            return 'Leave room for input by choosing an output budget below the context window.';
        if (!(p.temperature >= 0 && p.temperature <= 2 && p.top_p >= 0 && p.top_p <= 1))
            return 'Temperature must be 0–2 and top P must be 0–1.';
        try {
            const url = new URL(p.endpoint);
            if (!['http:', 'https:'].includes(url.protocol) || !url.hostname || url.username || url.password ||
                url.search || url.hash || /[\s\\{}]/.test(p.endpoint)) throw Error();
        } catch { return 'Enter an HTTP(S) API base URL without credentials, query or fragment.'; }
        if (p.key_env && !/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(p.key_env))
            return 'Enter the environment variable name that holds the API key.';
        return '';
    }

    function handoff(p, format) {
        const request = {model:p.model, temperature:p.temperature, top_p:p.top_p, max_tokens:p.output,
            messages:[{role:'user', content:'Hello'}]};
        if (format === 'curl') {
            const quote = value => "'" + value.replaceAll("'", "'\\''") + "'";
            const args = ['curl --fail-with-body ' + quote(p.endpoint + '/chat/completions'),
                "  -H 'Content-Type: application/json'"];
            if (p.key_env) args.push('  -H "Authorization: Bearer ${' + p.key_env + '}"');
            args.push('  --data-binary ' + quote(JSON.stringify(request)));
            return args.join(' \\\n');
        }
        if (format === 'json') return pretty({base_url:p.endpoint, api_key_env:p.key_env || null,
            context_window:p.context, request});
        const options = {baseURL:p.endpoint};
        if (p.key_env) options.apiKey = '{env:' + p.key_env + '}';
        const sampling = {temperature:p.temperature, top_p:p.top_p};
        return pretty({$schema:'https://opencode.ai/config.json', model:'ki-profile/' + p.model,
            small_model:'ki-profile/' + p.model, enabled_providers:['ki-profile'],
            provider:{'ki-profile':{npm:'@ai-sdk/openai-compatible', name:p.name, options,
                models:{[p.model]:{name:p.model, limit:{context:p.context, output:p.output}}}}},
            agent:{build:sampling, plan:sampling}});
    }

    function selectOptions(items, selected) {
        return Object.entries(items).map(([id, label]) => '<option value="' + esc(id) + '"' +
            (id === selected ? ' selected' : '') + '>' + esc(label) + '</option>').join('');
    }

    function field(label, id, value, attrs = '') {
        return '<label>' + label + '<input id="if-' + id + '" value="' + esc(value) + '" ' + attrs + '></label>';
    }

    // All three layers use the same 480-unit square. Angles start at twelve o'clock.
    function point(radius, angle) {
        const radians = angle * Math.PI / 180;
        return [240 + radius * Math.sin(radians), 240 - radius * Math.cos(radians)].join(' ');
    }
    function arc(radius, from, to) {
        return 'A ' + radius + ' ' + radius + ' 0 ' + (Math.abs(to-from) > 180 ? 1 : 0) +
            ' ' + (to > from ? 1 : 0) + ' ' + point(radius,to);
    }
    function ring(items, selected, kind, outer, inner, active) {
        const sweep = 360 / items.length;
        return items.map(({id,label}, i) => {
            const mid = i * sweep, from = mid - sweep/2 + 1, to = mid + sweep/2 - 1;
            const radius = (outer + inner) / 2;
            const reverse = mid > 90 && mid < 270;
            const path = 'M ' + point(outer,from) + arc(outer,from,to) + ' L ' +
                point(inner,to) + arc(inner,to,from) + ' Z';
            const caption = 'M ' + point(radius,reverse ? to : from) +
                arc(radius,reverse ? to : from,reverse ? from : to);
            const track = 'if-track-' + kind + i;
            const limit = Math.min(37, Math.floor(radius * sweep * Math.PI / 180 / 8) - 3);
            const text = label.length > limit ? label.slice(0,limit-1) + '…' : label;
            const running = id != null && id === active;
            const attributes = id == null ? 'aria-hidden="true"' : 'role="button" tabindex="0" data-' +
                kind + '="' + esc(id) + '" aria-label="' + esc(kind + ' · ' + label + (running ? ' · Active' : '')) +
                '" aria-pressed="' + (id === selected) + '"';
            return '<g class="if-segment if-' + kind + (running ? ' active' : '') + (id === selected ? ' selected' : '') + '" ' +
                attributes + '><title>' + esc(label) + '</title><path class="if-band" d="' + path + '"/>' +
                '<path fill="none" id="' + track + '" d="' + caption + '"/><text dy=".32em">' +
                '<textPath href="#' + track + '" startOffset="50%" text-anchor="middle">' +
                (running ? '● ' : '') + esc(text) + '</textPath></text></g>';
        }).join('');
    }

    function wheelMarkup() {
        return '<section class="if-overview" aria-label="Inference overview"><div class="if-dial">' +
            '<svg viewBox="0 0 480 480" aria-label="Choose a runtime and model">' +
            '<circle class="if-ticks" cx="240" cy="240" r="236"/>' +
            '<g id="if-runtime-ring" role="group" aria-label="Runtimes"></g>' +
            '<g id="if-model-ring" role="group" aria-label="Available models"></g></svg>' +
            '<div class="if-core"><span class="if-signal" id="if-signal"></span>' +
            '<button type="button" id="if-endpoint-copy" aria-label="Copy harness endpoint">' +
            '<span id="if-endpoint-node"></span> <span aria-hidden="true">⧉</span></button>' +
            '<b id="if-core-context"></b><small id="if-context-type"></small>' +
            '<div class="if-core-actions" id="if-core-actions"></div></div></div>' +
            '<div class="if-inventory"><div class="if-ring-key"><span>Outer · Runtime</span><span>Inner · Model</span></div>' +
            '<h2 id="if-runtime-node"></h2><div class="if-inventory-head"><h3>Available models</h3>' +
            '<span id="if-count"></span></div><div id="if-inventory-rows"></div>' +
            '<div id="if-page-controls"></div><p id="if-serving"></p></div></section>';
    }

    function mount(root, snapshot, profiles) {
        const initial = profiles[sessionStorage.getItem('ki-profile')] || Object.values(profiles)[0];
        const requested = routeOptions().get('model');
        const preview = snapshot.models.find(m=>m.id===requested && m.available);
        let profile = initial || defaults(snapshot);
        if (preview) {
            profile = {...defaults(snapshot), name:'Preview · '+preview.id, model:preview.id,
                runtime:preview.runtime || 'ki', ...(preview.runtime==='unsloth'?unslothDefaults:{})};
        } else if (requested) notice('Model unavailable. Showing the current profile.');
        let format = 'opencode';
        const discoveries = new Map();
        const runtimeDrafts = new Map();
        let pendingAction = '', page = 0, statusTimer, refreshVersion = 0, stale = false;
        let lastSelection;
        const pageSize = 6;
        root.innerHTML = '<div class="if-work"><div class="if-heading"><h1>Inference</h1>' +
            '<div class="actions"><a id="if-evals" href="#evaluations">Evaluation card ↗</a><a href="#specs">Spec library ↗</a></div></div>' +
            wheelMarkup() + '<section id="if-desktop" hidden></section>' +
            '<div class="if-columns"><section><div class="if-section-head"><h2>Inference profile</h2>' +
            '<button type="button" id="if-new">New profile</button></div>' +
            '<label>Saved profiles<select id="if-profiles"></select></label><form id="if-form"></form></section>' +
            '<div><section><h2>Runtime status</h2><div id="if-observation"></div></section>' +
            '<section><h2>Harness handoff</h2><label>Export format<select id="if-format">' +
            selectOptions(formats, format) + '</select></label><p id="if-help"></p>' +
            '<pre tabindex="0"><code id="if-export"></code></pre><div class="actions">' +
            '<button id="if-copy">Copy</button><button id="if-download">Download</button></div>' +
            '<small id="if-key-hint"></small></section></div></div></div>';
        const form = $('if-form');
        function fields() {
            const runtime = profile.runtime;
            const local = managedRuntime(runtime);
            if (local && !availableModels(snapshot, runtime).some(m => m.id === profile.model))
                profile = {...profile, model:''};
            form.innerHTML = field('Profile name','name',profile.name,'required maxlength="100"') +
                '<label>Runtime<select id="if-runtime">' + selectOptions(runtimes,runtime) + '</select></label>' +
                (local ? '<label>Model<select id="if-model" required>' +
                    selectOptions({'':'Choose a model', ...Object.fromEntries(availableModels(snapshot,runtime).map(m => [m.id,m.id]))},profile.model) +
                    '</select></label>' : field('Model identifier','model',profile.model,'list="if-models" required maxlength="256"')) +
                (local ? '' : '<datalist id="if-models"></datalist>') +
                field('API base URL', 'endpoint', local ? snapshot.endpoint : profile.endpoint,
                    local ? 'readonly' : 'type="url" required maxlength="2048"') +
                field('API key environment variable','key',profile.key_env, local ? 'readonly' : 'placeholder="Optional"') +
                '<div class="if-pairs">' + field('Context window · tokens','context',profile.context,'type="number" required min="2" step="1"') +
                field('Max output · tokens','output',profile.output,'type="number" required min="1" step="1"') +
                field('Temperature','temperature',profile.temperature,'type="number" required min="0" max="2" step="any"') +
                field('Top P','top-p',profile.top_p,'type="number" required min="0" max="1" step="any"') + '</div>' +
                '<div class="if-budget" aria-hidden="true"><span></span></div><small id="if-budget-text"></small>' +
                '<div class="actions"><button class="primary" type="submit">Save profile</button></div>';
            const options = Object.fromEntries(Object.values(profiles).map(p => [p.id,p.name]));
            if (!profiles[profile.id]) options[profile.id] = 'Unsaved profile';
            $('if-profiles').innerHTML = selectOptions(options, profile.id);
            update();
        }
        function read() {
            return {...profile, runtime:val('if-runtime'), name:val('if-name').trim(), model:val('if-model').trim(),
                endpoint:val('if-endpoint').trim().replace(/\/+$/, ''), key_env:val('if-key').trim(),
                context:$('if-context').valueAsNumber, output:$('if-output').valueAsNumber,
                temperature:$('if-temperature').valueAsNumber, top_p:$('if-top-p').valueAsNumber};
        }
        function drawWheel(p, ids, observed, controls, missing) {
            const service = snapshot.service, local = managedRuntime(p.runtime);
            const active = !stale && service.state === 'ready' ? service.runtime || 'ki' : null;
            const current = active === p.runtime;
            const focus = document.activeElement?.closest('.if-overview [data-runtime], .if-overview [data-model], .if-overview [data-page]');
            const focusArea = focus?.parentElement?.id;
            const focusKey = focus && Object.keys(focus.dataset)[0];
            const focusValue = focusKey && focus.dataset[focusKey];
            const empty = local ? 'No local models' : observed?.pending ? 'Checking endpoint…' :
                observed?.models ? 'No models advertised' : 'Discover models';
            const index = ids.indexOf(p.model);
            const selection = JSON.stringify([p.id,p.runtime,p.endpoint,p.model,index]);
            if (selection !== lastSelection) {
                page = index < 0 ? 0 : Math.floor(index/pageSize);
                lastSelection = selection;
            }
            const pages = Math.max(1,Math.ceil(ids.length/pageSize));
            page = Math.min(page,pages-1);
            const visible = ids.slice(page * pageSize,(page+1) * pageSize);
            $('if-runtime-ring').innerHTML = ring(Object.entries(runtimes).map(([id,label]) =>
                ({id,label})),p.runtime,'runtime',229,183,active);
            $('if-model-ring').innerHTML = ring(visible.length ? visible.map(id => ({id,label:id.replace(/^unsloth-/,'')})) :
                [{id:null,label:empty}],p.model,'model',177,127,current ? service.model : null);
            $('if-runtime-node').textContent = runtimes[p.runtime];
            $('if-count').textContent = local || observed?.models ? ids.length : '—';
            $('if-inventory-rows').innerHTML = visible.map(id =>
                '<button class="if-model-row" aria-pressed="' + (id === p.model) + '" data-model="' + esc(id) +
                '"><span>' + esc(id) + '</span><span class="if-choice" aria-hidden="true"></span></button>').join('') ||
                '<p class="if-no-models">' +  (local ? link('models','Add models') + ' under /Users/Shared/Models and restart KI.' : esc(
                    observed?.message || 'Check the endpoint to see its advertised models.')) + '</p>';
            $('if-page-controls').innerHTML = pages > 1 ? '<button data-page="-1" aria-label="Previous models"' +
                (page === 0 ? ' disabled' : '') + '>←</button> ' + (page+1) + ' / ' + pages +
                ' <button data-page="1" aria-label="Next models"' + (page+1 === pages ? ' disabled' : '') + '>→</button>' : '';

            const state = local ? (stale ? 'stale' : missing ? 'missing' :
                (service.runtime || 'ki') === p.runtime ? service.state : 'stopped') : observed?.models ? 'ready' : observed?.pending ? 'checking' : 'unknown';
            const busy = local && {start:'Starting',stop:'Stopping',restart:'Restarting'}[pendingAction];
            $('if-signal').textContent = busy || ({missing:'Setup needed',external:'External listener',stale:'Status unknown',checking:'Checking',
                unknown:observed ? 'Unverified' : 'Unchecked'}[state] || serviceLabels[state] || 'Unknown');
            $('if-signal').dataset.state = busy ? 'starting' : state;
            const endpointButton = $('if-endpoint-copy');
            $('if-endpoint-node').textContent = p.endpoint || 'Set endpoint';
            endpointButton.title = p.endpoint ? 'Copy ' + p.endpoint : 'Enter an API base URL below';
            endpointButton.setAttribute('aria-label',p.endpoint ? 'Copy harness endpoint' : 'Set API base URL');
            const loaded = current && service.model === p.model && service.active_context > 0;
            const context = loaded ? service.active_context : p.context;
            $('if-core-context').textContent = Number.isInteger(context) && context > 0 ? context.toLocaleString() : '—';
            $('if-context-type').textContent = (loaded ? 'Loaded' : 'Profile') + ' context · tokens';
            $('if-core-actions').innerHTML = controls || (local ?
                '<button data-refresh' + (pendingAction ? ' disabled' : '') + '>Refresh</button>' :
                '<button data-discover' + (!p.endpoint || observed?.pending ? ' disabled' : '') + '>Check endpoint</button>');
            $('if-serving').innerHTML = '<small>● Active · ' + esc(active ? runtimes[active] : stale ? 'Unknown' : 'None') +
                '</small><strong>' + esc(active ? service.model : stale ? 'Refresh status' : 'No model serving') + '</strong>' +
                (local ? '<button data-refresh' + (pendingAction ? ' disabled' : '') + '>Refresh status ↻</button>' : '');
            if (focusArea && focusKey) {
                const target = [...$(focusArea).querySelectorAll('[data-' + focusKey + ']')].find(el =>
                    el.dataset[focusKey] === focusValue && !el.disabled);
                (target || $(focusArea).querySelector('button:enabled'))?.focus({preventScroll:true});
            }
        }

        const overview = root.querySelector('.if-overview');
        overview.addEventListener('click', event => {
            const target = event.target.closest('[data-runtime],[data-model],[data-page],button');
            if (!target) return;
            if (target.dataset.runtime) chooseRuntime(target.dataset.runtime);
            else if (target.dataset.model) { $('if-model').value = target.dataset.model; update(); }
            else if (target.dataset.page) { page = Math.max(0,page + Number(target.dataset.page)); update(); }
            else if (target.id === 'if-endpoint-copy') {
                const endpoint = read().endpoint;
                if (endpoint) navigator.clipboard.writeText(endpoint).then(() => notice('Endpoint copied')).catch(err => notice(err.message));
                else $('if-endpoint').focus();
            }
            else operate(event);
        });
        overview.addEventListener('keydown', event => {
            const segment = event.target.closest('svg [role="button"]');
            if (segment && ['Enter',' '].includes(event.key)) {
                event.preventDefault();
                segment.dispatchEvent(new MouseEvent('click',{bubbles:true}));
            }
        });
        function update() {
            const p = read(), service = snapshot.service;
            $('if-evals').href = managedRuntime(p.runtime) && p.model ? '#evaluations/' + encodeURIComponent(p.model) : '#evaluations';
            const error = validate(p);

            const share = p.output / p.context;
            form.querySelector('.if-budget span').style.width = Number.isFinite(share) ? Math.min(100, share*100) + '%' : '0%';
            $('if-budget-text').textContent = p.context > p.output && p.output > 0 ?
                (p.context-p.output).toLocaleString() + ' tokens available for input at maximum output.' : 'Check the token budget.';
            $('if-export').textContent = error || handoff(p, format);
            $('if-copy').disabled = $('if-download').disabled = Boolean(error);
            $('if-help').textContent = {opencode:'Project opencode.json. The profile selects its provider for this project and sets sampling for Build and Plan.',
                curl:'Run this request from a terminal that can reach the endpoint.',
                json:'Use these connection and request fields in an OpenAI-compatible client.'}[format];
            $('if-key-hint').textContent = p.key_env ? 'Set ' + p.key_env + ' in the harness environment before connecting.' : 'This profile uses an endpoint without an API key.';
            let status = '<p>Externally managed. Load the model with a ' + esc(p.context) +
                '-token context in ' + esc(runtimes[p.runtime]) + '.</p>';
            const observed = discoveries.get(p.endpoint);
            const local = managedRuntime(p.runtime);
            const inventory = local ? availableModels(snapshot,p.runtime) : [];
            const ids = local ? inventory.map(m => m.id) : observed?.models || [];
            const available = ids.includes(p.model);
            const selected = inventory.find(m => m.id === p.model);
            const activeRuntime = service.runtime || 'ki';
            const sameRuntime = activeRuntime === p.runtime;
            const matches = sameRuntime && service.model === p.model && service.active_context === p.context;
            const managed = service.ownership === 'managed';
            const launchable = local && !stale && available && selected.installed !== false && !error && Number.isInteger(p.context) && p.context > 0 && p.context <= 2147483647;
            const start = launchable && ['stopped','failed'].includes(service.state) && !service.pid;
            const restart = launchable && service.state === 'ready' && managed && !matches;
            const stop = local && sameRuntime && !stale && managed && service.pid && ['ready','unhealthy','starting'].includes(service.state);
            const controls = (compact) => {
                const actionButton = (action, label) => '<button data-runtime-action="' + action + '"' +
                    (pendingAction ? ' disabled' : '') + '>' + label + '</button>';
                let buttons = start ? actionButton('start',compact ? 'Start' : 'Start with profile') :
                    restart ? actionButton('restart',sameRuntime ? (compact ? 'Restart' : 'Restart with profile') : (compact ? 'Load' : 'Switch runtime and load')) : '';
                if (stop && compact) buttons += actionButton('stop','Stop');
                return buttons;
            };
            drawWheel(p, ids, observed, controls(true), selected?.installed === false);
            if (!local) {
                $('if-models').innerHTML = ids.map(id => '<option value="' + esc(id) + '"></option>').join('');
                status += '<small>' + esc(observed?.message || 'Endpoint status unverified') + '</small>' +
                    (ids.length ? '<p>' + (ids.includes(p.model) ? 'Selected model is advertised.' : 'Choose an advertised model in the model field.') + '</p>' : '') +
                    '<div class="actions"><button id="if-discover">Check endpoint &amp; list models</button></div>';
            }
            if (local) {
                status = (selected?.installed === false ? '<p>Install ' + (p.runtime === 'omlx' ? 'oMLX in Applications or the CLI at ' : runtimes[p.runtime]+' at ') +
                    '<code>' + esc(selected.executable) + '</code> to load this model.</p>' : '') +
                    row(runtimes[activeRuntime], stale ? badge('Status unknown') : serviceBadge(service.state) + serviceReason(service)) + row('Observed model', esc(stale ? 'Unknown' : service.model || 'Unavailable')) +
                    row('Loaded context', esc(stale ? 'Unknown' : service.active_context?.toLocaleString() || 'Unknown')) +
                    '<small>' + (stale ? 'Refresh to check the runtime.' : service.state === 'ready' && matches ? 'Running with this model and context.' : !available ? 'Selected artifact is unavailable locally.' :
                        'The profile describes the requested model and context.') + '</small><div class="actions">' +
                    controls(false) +
                    link('services/llama','Service controls') + ' ' + link('models','Model inventory') + '</div>' +
                    btn('Copy client key','clientkey');
            }
            $('if-observation').innerHTML = status + (local ? '<div class="actions"><button id="if-refresh">Refresh status</button></div>' : '');
        }
        form.addEventListener('input', e => {
            // The runtime's change handler rebuilds the fields before updating the preview.
            if (e.target.id !== 'if-runtime') update();
        });
        $('if-format').onchange = () => { format = val('if-format'); update(); };
        function chooseRuntime(runtime) {
            if (profile.runtime === runtime) return;
            const p = read();
            runtimeDrafts.set(profile.runtime,{model:p.model, endpoint:p.endpoint, key_env:p.key_env,
                context:p.context,output:p.output,temperature:p.temperature,top_p:p.top_p});
            const draft = runtimeDrafts.get(runtime);
            profile = managedRuntime(runtime) ?
                {...p, ...(draft || (runtime === 'unsloth' ? unslothDefaults : {})),
                    runtime, model:preferred(snapshot, runtime, draft?.model), endpoint:snapshot.endpoint, key_env:'KI_CLIENT_KEY'} :
                {...p, runtime, model:'', endpoint:runtime === 'lmstudio' ? 'http://127.0.0.1:1234/v1' : '', key_env:'', ...draft};
            page = 0;
            fields();
            if (!managedRuntime(runtime) && profile.endpoint && !discoveries.has(profile.endpoint)) $('if-discover').click();
        }
        form.onchange = e => {
            if (e.target.id === 'if-model') update();
            if (e.target.id === 'if-runtime') chooseRuntime(e.target.value);
        };
        $('if-profiles').onchange = () => {
            const next = profiles[val('if-profiles')];
            if (next) { page = 0; runtimeDrafts.clear(); profile = next; sessionStorage.setItem('ki-profile', next.id); fields(); }
        };
        $('if-new').onclick = () => { page = 0; runtimeDrafts.clear(); profile = {...defaults(snapshot), name:''}; fields(); $('if-name').focus(); };
        form.onsubmit = async e => {
            e.preventDefault();
            const p = read(), error = validate(p);
            if (error) return notice(error);
            const button = form.querySelector('[type="submit"]');
            button.disabled = true;
            try {
                const saved = await api('inference/profiles', p);
                profiles[saved.id] = saved;
                if (!form.isConnected || profile.id !== saved.id) return;
                const changed = JSON.stringify(read()) !== JSON.stringify(p);
                profile = saved;
                sessionStorage.setItem('ki-profile', saved.id);
                if (changed) {
                    $('if-profiles').selectedOptions[0].textContent = saved.name;
                    notice('Earlier edits saved. The latest edits are still in the form.');
                } else {
                    fields();
                    notice('Profile saved');
                }
            } catch (err) { notice(err.message); }
            finally { button.disabled = false; }
        };
        $('if-copy').onclick = () => navigator.clipboard.writeText($('if-export').textContent)
            .then(() => notice('Configuration copied')).catch(err => notice(err.message));
        $('if-download').onclick = () => downloadText({opencode:'opencode.json',curl:'inference.sh',json:'connection.json'}[format],
            $('if-export').textContent + '\n', format === 'curl' ? 'text/plain' : 'application/json');
        async function operate(e) {
            const button = e.target.closest('button');
            if (!button) return;
            const action = button.dataset.runtimeAction;
            const p = read();
            if (button.id === 'if-discover' || button.hasAttribute('data-discover')) {
                const endpoint = p.endpoint;
                try {
                    const url = new URL(endpoint + '/models');
                    if (!/^https?:$/.test(url.protocol) || url.username || url.password || url.search || url.hash)
                        throw Error('Check the API base URL.');
                    if (discoveries.get(endpoint)?.pending) return;
                    discoveries.set(endpoint,{pending:true,message:'Checking endpoint…'});
                    update();
                    const response = await fetch(url, {credentials:'omit', redirect:'error', signal:AbortSignal.timeout(6000)});
                    if (!response.ok) throw Error('Endpoint returned HTTP ' + response.status + '.');
                    const body = await response.json();
                    if (!Array.isArray(body.data)) throw Error('Expected an OpenAI-compatible model list.');
                    const models = body.data.map(m => m?.id).filter(id => typeof id === 'string');
                    discoveries.set(endpoint,{models:[...new Set(models)], message:models.length + ' models advertised by this endpoint.'});
                } catch (err) {
                    discoveries.set(endpoint,{message:err.message + ' This browser check requires CORS access and sends no API key.'});
                }
                if (form.isConnected) update();
                return;
            }
            if (!action && button.id !== 'if-refresh' && !button.hasAttribute('data-refresh')) return;
            if (pendingAction || !managedRuntime(p.runtime)) return;
            if (action === 'stop' && !confirm('Stop the active inference service?')) return;
            if (action === 'restart' && !confirm('Stop ' + runtimes[snapshot.service.runtime || 'ki'] + ' and load ' + p.model + ' with ' + runtimes[p.runtime] + '?')) return;
            clearTimeout(statusTimer);
            refreshVersion++;
            pendingAction = action || 'refresh';
            update();
            try {
                if (action) snapshot.service = await api('service/' + action, action === 'stop' ? {} :
                    {runtime:p.runtime,model:p.model,context_size:p.context,output:p.output});
                snapshot = await api('state');
                stale = false;
                if (form.isConnected && managedRuntime(read().runtime)) {
                    profile = read();
                    fields();
                }
            } catch (err) { stale = true; notice(err.message); }
            finally {
                pendingAction = '';
                if (form.isConnected) { update(); observeStatus(); desktopStatus(); }
            }
        }
        const desktop = $('if-desktop');
        async function desktopStatus() {
            try {
                const info = await api('inference/desktop');
                if (!info || !desktop.isConnected) return;
                desktop.hidden = false;
                const detail = info.detail || (info.model ? info.model +
                    (info.context ? ' · ' + info.context.toLocaleString() + ' context · ' + info.output.toLocaleString() + ' output' : '') : '');
                const html = '<div class="if-section-head"><h2>OpenCode Desktop</h2>' + serviceBadge(info.server) + '</div>' +
                    '<p>' + esc(info.state) + '' + (detail ? ' · ' + esc(detail) : '') + '</p>' +
                    '<div class="actions"><button data-sync>Sync loaded model</button>' +
                    '<button data-password>Copy server password</button>' + link('services/opencode','Server controls') + '</div>' +
                    '<small>In Desktop, add http://127.0.0.1:18766 as a server with username opencode. Set it as the default for future launches.</small>';
                if (desktop.dataset.rendered !== html) {
                    desktop.innerHTML = html;
                    desktop.dataset.rendered = html;
                }
            } catch (err) { if (desktop.isConnected) desktop.textContent = err.message; }
        }
        desktop.onclick = async event => {
            try {
                if (event.target.hasAttribute('data-password')) {
                    const result = await api('inference/desktop-password', {});
                    await navigator.clipboard.writeText(result.password);
                    notice('OpenCode server password copied');
                } else if (event.target.hasAttribute('data-sync')) {
                    await api('inference/desktop-sync', {});
                    await desktopStatus();
                }
            } catch (err) { notice(err.message); }
        };
        desktopStatus();
        function observeStatus() {
            clearTimeout(statusTimer);
            const version = refreshVersion;
            statusTimer = setTimeout(async () => {
                if (!form.isConnected || version !== refreshVersion || pendingAction) return;
                if (!document.hidden) desktopStatus();
                if (!document.hidden) {
                    try {
                        const live = await api('inference/status');
                        if (!form.isConnected || version !== refreshVersion) return;
                        const changed = stale || JSON.stringify(live) !== JSON.stringify(snapshot.service);
                        snapshot.service = live;
                        stale = false;
                        if (changed) update();
                    } catch {
                        if (!form.isConnected || version !== refreshVersion) return;
                        stale = true;
                        update();
                    }
                }
                observeStatus();
            }, snapshot.service.state === 'starting' ? 2500 : 8000);
        }
        $('if-observation').onclick = operate;
        observeStatus();
        fields();
    }
    return {mount};
})();

function downloadText(name, contents, type) {
    const url = URL.createObjectURL(new Blob([contents], {type}));
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}
