'use strict';

// Grading replaces the summary score with a weighted result. The original
// machine score stays with the selected attempt, including any disqualification.
async function evaluationReport(previous) {
    const report = await api('evaluations');
    const known = new Map(previous?.runs.map(r => [r.id, r.automated]));
    const graded = report.runs.filter(r => r.status === 'complete' && Number.isFinite(r.human));
    for (const r of graded) {
        r.automated ??= known.get(r.id);
        if (!Number.isFinite(r.automated)) {
            const trial = await api('evaluations/' + r.id);
            r.automated = trial.attempts.at(trial.selected_round ?? -1)?.score;
        }
    }
    return report;
}

function automaticScore(r) {
    return Number.isFinite(r.human) ? r.automated : r.score;
}

function evalTrials(report, config, track, combined) {
    return report.runs.filter(r => r.version === report.version && r.harness === report.harness &&
        r.artifact.fingerprint === report.fingerprints[r.config.model] && r.track === track &&
        r.status === 'complete' && Object.keys(config).every(k => (k==='sampling' ? r.config[k]??'baseline' : r.config[k]) === config[k]) &&
        (combined ? Number.isFinite(r.human) && Number.isFinite(r.score) : Number.isFinite(automaticScore(r))));
}

// The newest measured settings can differ between models. Keep the actual
// attempts separate from the averages computed for a single configuration.
function evalRecent(report, track, combined) {
    return evalTrials(report, {}, track, combined)
        .sort((a,b)=>(b.ended ?? b.created ?? 0) - (a.ended ?? a.created ?? 0));
}

function evalSettings(run) {
    const {model, context, output, effort, sampling = 'baseline'} = run.config;
    return {model, context, output, effort, sampling};
}

function evalPass(r, combined) {
    const score=combined ? r.score : automaticScore(r);
    return score>=90 && !!r.checks && Object.values(r.checks).every(Boolean);
}

function evalStats(report, config, track, combined) {
    const same = evalTrials(report, config, track, combined).map(r => ({
        ...r, score:combined ? r.score : automaticScore(r)
    }));
    function mean(key) {
        const values = same.map(r => r[key]).filter(Number.isFinite);
        return values.length ? values.reduce((n,v) => n+v,0)/values.length : null;
    }
    const score = mean('score');
    const skill = key => {
        const values=same.map(r=>r.skills?.[key]).filter(Number.isFinite);
        return values.length ? values.reduce((a,b)=>a+b,0)/values.length : null;
    };
    const reliability = same.length>=3 ? 100*same.filter(r=>evalPass(r,combined)).length/same.length : null;
    return {score, reliability, skill, latest:mean('latest'), human:mean('human'), first:mean('first'), objective:mean('objective'), reviewer:mean('reviewer'),
        rounds:mean('rounds'), seconds:mean('seconds'), tokens:mean('tokens'), n:same.length, fingerprint:same[0]?.artifact.fingerprint,
        sd:same.length > 1 ? Math.sqrt(same.reduce((n,r) => n+(r.score-score)**2,0)/same.length) : null};
}

function evaluationCohorts(report) {
    const choices=Object.keys(report.suites || {[report.version]:report}).map(version=>({
        version,harness:report.harness,archive:false,count:0
    }));
    for(const {version,harness,status,ended} of report.runs){
        if(status!=='complete') continue;
        let choice=choices.find(c=>c.version===version && c.harness===harness);
        if(!choice){
            choice={version,harness,archive:true,count:0};
            choices.push(choice);
        }
        choice.count++;
        if(ended) choice.last=Math.max(choice.last||0,ended);
    }
    return choices;
}

function evaluationModelLabel(id) {
    const base=id.replace(/^unsloth-/,'');
    const match=base.match(/-(ud-\w+|q\d_\w+|\d+-\d+bit-mixed|\d+bit)$/i);
    const name=(match ? base.slice(0,match.index) : base)
        .replace(/^qwen38-flash-next$/i,'Qwen3.8 Flash Next')
        .replace(/^qwen(\d+(?:\.\d+)?)/i,'Qwen$1').replace(/^deepseek-v4-1-flash/i,'DeepSeek V4.1 Flash').replace(/^deepseek-v4-flash/i,'DeepSeek V4 Flash')
        .replace(/coder-next/i,'Coder Next').replace(/-35b-a3b/i,' 35B A3B').replace(/-27b/i,' 27B').replace(/-/g,' ');
    const variant=(match?.[1]||'').replace(/^(\d+)-(\d+)bit-mixed$/,'$1.$2-bit mixed')
        .replace(/^(\d+)bit$/,'$1-bit').replace(/^(?:ud-)?i?q\d_\w+$/i,q=>q.toUpperCase());
    return {name,variant};
}

function evaluationSearch(query, text) {
    const words = query.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
    const target = text.toLowerCase().replace(/[^a-z0-9]/g,'');
    return words.every(word=>target.includes(word));
}

function evaluationWorkspace(root, snapshot, report, requested) {
    const models = snapshot.models;
    const initial = models.find(m=>m.id===requested) || models.find(m=>m.id===snapshot.service.model) || models[0];
    if (!initial) { root.innerHTML=empty('No local models discovered.'); return; }
    const k = n => (n/1024)+'K';
    const fmt = n => Number.isFinite(n) ? String(+n.toFixed(1)) : 'N/A';
    const points = n => Number.isFinite(n) ? String(+n.toFixed(2)) : 'N/A';
    const options = (list, format=String) => list.map(x=>'<option value="'+esc(x)+'">'+esc(format(x))+'</option>').join('');
    const trialsLabel = n => n+' trial'+(n===1?'':'s');
    const presets = {standard:'T 1.0',baseline:'T 0.2',penalty:'T 0.6 · penalty 1.1'};
    const label = c => [k(c.context),c.effort,k(c.output)+' out',presets[c.sampling??'baseline']].join(' · ');
    const effortNames = Object.keys(report.efforts);
    const select = (id,name,list,format) => '<label>'+name+'<select id="ev-'+id+'">'+options(list,format)+'</select></label>';
    const short = id => id.replace(/^unsloth-/, 'Unsloth · ').replace(/qwen38-flash-next/i,'Qwen3.8 Flash Next')
        .replace(/qwen(\d+(?:\.\d+)?)/i,'Qwen$1').replace(/deepseek-v4-flash/i,'DeepSeek V4 Flash')
        .replace(/coder-next/i,'Coder Next').replace(/ud-\w+$/i,q=>q.toUpperCase()).replace(/-/g,' ');
    let baseline = null;
    const suites=report.suites||{[report.version]:report};
    const cohorts=evaluationCohorts(report);
    let suiteIndex=0, modelId=initial.id;
    const versionName=v=>v.replace('ki-benchmark-','KI Benchmark ').replace(/^budget-/,'Budget ');
    const cohortName=c=> versionName(c.version)+
        (c.harness===report.harness?'':' · archive '+c.harness.slice(0,6));
    const current=()=>cohorts[suiteIndex];
    const selected=()=>({...report,version:current().version,harness:current().harness});
    function archiveLabel(c) {
        const day=c.last && new Date(c.last*1000).toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'});
        const repeated=cohorts.some(other=>other!==c && other.archive && other.version===c.version);
        return day && !repeated ? day : c.harness.slice(0,6);
    }
    function suiteButtons(archive) {
        return cohorts.map((c,i)=>c.archive===archive ?
            `<button data-suite="${i}" aria-pressed="false" title="${esc(cohortName(c))} · ${trialsLabel(c.count)}">
               ${esc(versionName(c.version))}${archive?'<small>'+esc(archiveLabel(c))+'</small>':''}
               <span aria-label="${trialsLabel(c.count)}">${c.count}</span></button>` : '').join('');
    }
    root.innerHTML = `<div class="ev" id="ev-root"><div class="ev-head"><div><small>MODEL LAB　/　<span id="ev-version"></span></small>
        <h1>Evaluations</h1></div><a href="#inference">Inference →</a></div>
        <div class="ki-bar ev-switch"><div class="ki-views" aria-label="Evaluation views">
        <button data-view="compare" aria-pressed="true">Compare</button>
        <button data-view="plan" aria-pressed="false">Plan trials</button>
        <button data-view="history" aria-pressed="false">History</button></div>
        <small id="ev-summary"></small></div>
        <div id="ev-setup"><div id="ev-suite" class="ev-choices" role="group" aria-label="Benchmark">
            <div><b>Benchmark</b>${suiteButtons(false)}</div>
            ${cohorts.some(c=>c.archive)?'<div class="ev-archives"><b>Archive</b>'+suiteButtons(true)+'</div>':''}
        </div>
        <div class="ev-head ev-model-head"><h2>Models</h2>
            <input type="search" id="ev-search" placeholder="Find a model or runtime" aria-label="Find a model or runtime">
            <button id="ev-refresh">Refresh</button></div>
        <small id="ev-scope-label"></small>
        <div id="ev-recent" role="group" aria-label="Model"></div>
        <p id="ev-no-models" hidden>No matching models. <button id="ev-clear">Clear search</button></p>
        <div class="ev-controls" id="ev-filter">
        ${select('context','Total context',report.contexts,k)}
        ${select('effort','Thinking',effortNames,e=>e+(report.efforts[e]>0?' · '+k(report.efforts[e]):''))}
        ${select('output','Max output',report.outputs,k)}
        ${select('sampling','Sampling · top P 0.95',Object.keys(presets),id=>presets[id])}
        ${select('track','Track',report.tracks)}
        ${select('mode','Scoring',['Automated','Combined'])}</div>
        <p id="ev-explanation"></p></div>
        <div id="ev-comparison">
        <div class="ev-stage"><article id="ev-card"></article><section><div class="ev-head"><h2>Configuration scores</h2>
        <button id="ev-pin">Pin baseline</button></div>
        <label>Tested settings<select id="ev-tested"></select></label><div id="ev-trials"></div><p id="ev-base"></p><div id="ev-table"></div>
        <p id="ev-best"></p><small>N/A means no comparable score. Select any cell to preview it. Each cell averages completed trials at the selected output cap.</small></section></div>
        <section><h2>Compare models at selected settings</h2><div id="ev-ranks"></div>
        <details><summary>Role recommendations</summary><small>Based on skill scores at the selected settings. Requires three passing qualification runs in the same scoring mode.</small><div id="ev-roles"></div></details></section>
        </div><section id="ev-plan" hidden><div class="ev-head"><h2>Run Budget analysis</h2><span id="ev-estimate"></span></div>
        <details><summary>Benchmark and scoring</summary><p id="ev-brief"></p>
        <p id="ev-process"></p>
        <p>Automated scores use two parts deterministic checks to one part Astra. Human grades change the weights to 60%, 30% and 10%. Disqualified submissions score zero.</p>
        <p><span id="ev-rubric"></span></p></details>
        <div class="ev-controls">${select('scope','Candidates',['Selected model','All compatible models'])}
        ${select('sweep','Search',['Selected settings','Vary one setting at a time'])}
        ${select('repeat','Trials per setting',[1,3])}<label>Start after · local time<input type="datetime-local" id="ev-due"></label></div>
        <p>Each trial reserves idle inference and temporarily unloads the active KI model. Qualification and holdout add a recall challenge near 45% of the selected window. Three repeats are recommended for ranking.</p>
        <label><input type="checkbox" id="ev-ac"> Start trials only on AC power</label>
        <label><input type="checkbox" id="ev-consent"> Send synthetic submissions and checks to GPT-6.3 Astra · medium via Codex for independent review. Usage may be billed.</label>
        <div class="actions"><button class="primary" id="ev-queue">Queue evaluation</button><span id="ev-message" role="status"></span></div></section>
        <section id="ev-log" hidden><div class="ev-head"><h2>Queue and history</h2><button id="ev-pause"></button></div>
        <div id="ev-history"></div></section><section id="ev-details" hidden></section></div>`;
    const page=$('ev-root');
    function setView(view) {
        for (const button of page.querySelectorAll('[data-view]'))
            button.setAttribute('aria-pressed',String(button.dataset.view===view));
        $('ev-setup').hidden=view==='history';
        $('ev-comparison').hidden=view!=='compare';
        $('ev-plan').hidden=view!=='plan';
        $('ev-log').hidden=view!=='history';
        $('ev-details').hidden=true;
    }
    const modelButtons=new Map();
    function filterModels() {
        let visible=0;
        for(const button of modelButtons.values()){
            button.hidden=!evaluationSearch(val('ev-search'),button.dataset.search);
            if(!button.hidden) visible++;
        }
        $('ev-no-models').hidden=visible>0;
    }
    $('ev-search').oninput=filterModels;
    $('ev-output').value=16384;
    const recent = () => evalRecent(selected(),val('ev-track'),val('ev-mode')==='Combined')
        .filter(r=>models.some(m=>m.id===r.config.model));
    function useRun(run) {
        if (!run) return;
        const {model,...settings}=evalSettings(run);
        if(modelId!==model) baseline=null;
        modelId=model;
        for(const [key,value] of Object.entries(settings)) $('ev-'+key).value=value;
    }
    const opening = recent();
    const scored=new Set(opening.map(r=>r.config.model));
    const tiles=[...models].sort((a,b)=>Number(scored.has(b.id))-Number(scored.has(a.id)));
    useRun(opening.find(r=>r.config.model===initial.id) || (!requested && opening[0]));
    function config() {
        return {model:modelId,context:+val('ev-context'),output:+val('ev-output'),effort:val('ev-effort'),sampling:val('ev-sampling')};
    }
    function stats(c) {return evalStats(selected(),c,val('ev-track'),val('ev-mode')==='Combined');}
    function delta(a,b) {
        if (!b || !a.n || !b.n || a.fingerprint!==b.fingerprint) return '';
        const n=a.score-b.score;
        return ' <span class="ev-delta '+(n<0?'down':'')+'">'+(n>0?'+':'')+fmt(n)+'</span>';
    }
    function measured(c) {
        const combined=val('ev-mode')==='Combined';
        const latest=new Map(), settings=new Map();
        const key = cfg => JSON.stringify([cfg.model,cfg.context,cfg.output,cfg.effort,cfg.sampling ?? 'baseline']);
        for(const r of recent()){
            const id=r.config.model;
            if(!latest.has(id)) latest.set(id,r);
            if(id===c.model && !settings.has(key(r.config))) settings.set(key(r.config),r);
        }
        const matches = r => key(c)===key(r.config);
        const result = r => points(combined?r.score:automaticScore(r));
        $('ev-scope-label').textContent='Latest scores · '+val('ev-track')+' · '+val('ev-mode')+
            (combined && !latest.size ? ' · No graded results. Choose Automated for ungraded scores.' : '');
        // Keep the button nodes intact so keyboard focus survives a score refresh.
        for(const m of tiles){
            let button=modelButtons.get(m.id);
            const r=latest.get(m.id);
            if(!button){
                button=document.createElement('button');
                button.dataset.model=m.id;
                button.title=m.id;
                const {name,variant}=evaluationModelLabel(m.id);
                const details=[runtimeName(m.runtime),variant].filter(Boolean).join(' · ');
                button.dataset.search=[m.id,name,details].join(' ');
                button.innerHTML=`<small>${esc(details)}</small><span>${esc(name)}</span><strong></strong><small></small>`;
                modelButtons.set(m.id,button);
                $('ev-recent').append(button);
            }
            button.setAttribute('aria-pressed',String(m.id===c.model));
            button.classList.toggle('ev-untested',!r);
            button.querySelector('strong').textContent=r?result(r):'N/A';
            button.lastElementChild.textContent=r?label(r.config).replace('T ','T\u00a0'):!m.available?'File missing':combined?'No graded trials':'No trials here';
        }
        filterModels();
        const trials=evalTrials(selected(),c,val('ev-track'),combined);
        $('ev-trials').innerHTML=trials.length?'<small>View trials</small>'+trials.map(r=>
            `<button data-result="${esc(r.id)}">${esc(date(r.ended??r.created))} · ${result(r)}</button>`).join(''):'';
        const tested=$('ev-tested');
        tested.innerHTML='<option value="">'+(settings.size?'Untested selection':'No measured settings here')+'</option>'+
            [...settings.values()].map(r=>`<option value="${esc(r.id)}"${matches(r)?' selected':''}>${esc(label(r.config))} · ${points(stats(evalSettings(r)).score)}</option>`).join('');
        tested.disabled=!settings.size;
        tested.options[0].disabled=true;
    }
    function draw() {
        const c=config(), s=stats(c), model=models.find(m=>m.id===c.model);
        const suite=current(), def=suites[suite.version], v2=suite.version.startsWith('ki-benchmark-2.');
        const archived=suite.harness!==report.harness || !def;
        for(const b of $('ev-suite').querySelectorAll('button')){
            b.setAttribute('aria-pressed',String(+b.dataset.suite===suiteIndex));
            b.querySelector('span').textContent=cohorts[b.dataset.suite].count;
            b.querySelector('span').setAttribute('aria-label',trialsLabel(cohorts[b.dataset.suite].count));
        }
        measured(c);
        $('ev-sampling').disabled=archived;
        $('ev-version').textContent=cohortName(suite);
        $('ev-brief').textContent=def?.brief||'Historical results only';
        $('ev-rubric').textContent='Review points · '+Object.entries(def?.rubric||{}).map(([a,b])=>a+' '+b).join(' · ');
        $('ev-process').textContent=v2 ?
            'Discovery → project inspection → spec and plan → client revision → implementation → independent QA. Correctness 25, defect detection 15, tool use 10, context and change 10. Up to five repairs. Pass at 90 with all gates met.':
            'Foundation · statement analysis, sandbox checks and independent review.';
        if(archived) $('ev-process').textContent='This archived run uses the original rules and sampling.';
        if(suite.version==='ki-benchmark-2.1') $('ev-process').textContent+=' Up to two read retries. Grades apply to the selected attempt. Disqualification overrides earlier scores.';
        $('ev-repeat').disabled=v2 && val('ev-track')==='qualification';
        if($('ev-repeat').disabled)$('ev-repeat').value='3';
        $('ev-explanation').textContent=val('ev-mode')==='Automated'
            ? 'Automated includes all completed trials, even after grading. Your grade is shown separately.'
            : 'Combined includes graded trials only. Checks count for 60%, Astra for 30% and your grade for 10%.';
        if(val('ev-track')==='development')$('ev-explanation').textContent+=' Development scores are provisional.';
        const index=models.indexOf(model);
        const base=baseline && stats(baseline);
        $('ev-summary').textContent=short(c.model)+' · '+k(c.context)+' · '+val('ev-track')+
            ' · '+val('ev-mode')+' · '+(s.n ? points(s.score)+' pts' : 'Unmeasured')+
            (baseline ? ' · Baseline '+points(base.score) : '');
        page.querySelector('a[href^="#inference"]').href=model.available ?
            '#inference?'+new URLSearchParams({model:c.model}) : '#inference';
        const hue=[162,258,22,201,329][index%5];
        const art=Array.from({length:16},(_,i)=>`<ellipse cx="150" cy="75" rx="${49+i*3}" ry="${16+i}" transform="rotate(${i*(7+index*2)} 150 75)"/>`).join('');
        $('ev-card').style.setProperty('--h',hue);
        $('ev-card').innerHTML=`<div class="ev-head"><small>KI　/　${String(index+1).padStart(2,'0')}</small>
          <small>${runtimeName(model.runtime)}</small></div>
          <h2>${esc(short(c.model))}</h2><div class="ev-art"><svg viewBox="0 0 300 150" aria-hidden="true">${art}</svg>
          <strong>${points(s.score)}</strong></div><div class="ev-head"><b>${esc(label(c))}</b><span>${trialsLabel(s.n)}</span></div>
          ${[['First pass',s.first],['Latest',s.latest],...v2?[['Discovery',s.skill('requirements')],['Planning',s.skill('planning')],['Coding',s.skill('implementation')],
            ['Testing',s.skill('testing')],['Autonomy',s.skill('autonomy')],['Pass %',s.reliability]]:[],['Checks',s.objective],['Astra',s.reviewer],['Your grade',s.human]].map(([title,n])=>
            `<div class="ev-stat"><span>${title}</span><meter min="0" max="100" value="${n??0}"></meter><b>${fmt(n)}</b></div>`).join('')}
          <div class="ev-head"><small>${s.n ? val('ev-mode')==='Automated'?'AUTOMATED':'COMBINED':'UNSCORED'}</small>
          <small>σ ${fmt(s.sd)}　·　${fmt(s.rounds)} attempts</small></div>
          <small>${fmt(s.seconds)} s · ${fmt(s.tokens)} output tokens · ${s.seconds?fmt(s.tokens/s.seconds):'N/A'} tok/s</small>
          ${v2?'<p><small>Pass rate needs 3 trials. Discovery includes requirements. Autonomy covers tools, change and recovery.</small></p>':''}`;
        $('ev-base').textContent=baseline?'Baseline · '+label(baseline)+' · '+points(base.score):'Pin a measured configuration to compare changes in points.';
        $('ev-pin').disabled=!s.n && !baseline;
        $('ev-pin').textContent=baseline?'Clear baseline':'Pin baseline';
        let best=null;
        $('ev-table').innerHTML='<div class="ev-grid"><b>Effort</b>'+report.contexts.map(n=>'<b>'+k(n)+'</b>').join('')+
            effortNames.map(e=>'<span>'+esc(e)+'</span>'+report.contexts.map(n=>{
                const pick={...c,effort:e,context:n}, a=stats(pick);
                return `<button data-context="${n}" data-effort="${esc(e)}" aria-label="${k(n)} ${esc(e)} ${points(a.score)}" aria-pressed="${n===c.context&&e===c.effort}">${points(a.score)}${delta(a,base)}</button>`;
            }).join('')).join('')+'</div>';
        for(const output of report.outputs)for(const effort of effortNames)for(const context of report.contexts){
            const pick={...c,output,effort,context}, a=stats(pick);
            if(a.n>=3 && (!best || a.score>best.score)) best={...a,c:pick};
        }
        $('ev-best').textContent=best?'Best repeated setting · '+label(best.c)+' · '+points(best.score):'No configuration with three completed trials yet.';
        $('ev-ranks').innerHTML=models.map(m=>({id:m.id,...stats({...c,model:m.id})}))
            .sort((a,b)=>(b.score??-1)-(a.score??-1)).map(a=>row(`<button data-compare="${esc(a.id)}">${esc(short(a.id))}</button>`,
            esc((a.n?fmt(a.seconds)+'s · '+fmt(a.tokens)+' tokens · ':'')+trialsLabel(a.n)+' · '+points(a.score)))).join('');
        $('ev-roles').innerHTML=Object.entries({'Spec agent':'requirements','Planner':'planning','Coding agent':'implementation','Test author':'testing'}).map(([role,key])=>{
            const ranked=models.map(m=>{
                const trials=evalTrials(selected(),{...c,model:m.id},'qualification',val('ev-mode')==='Combined');
                const wins=trials.filter(r=>evalPass(r,val('ev-mode')==='Combined') && Number.isFinite(r.skills?.[key]));
                return {id:m.id,score:wins.length>=3?wins.reduce((sum,r)=>sum+r.skills[key],0)/trials.length:null};
            }).filter(r=>r.score!=null).sort((a,b)=>b.score-a.score);
            return row(role,ranked.length ? esc(short(ranked[0].id)+' · '+fmt(ranked[0].score)) : 'N/A');
        }).join('');
        const invalid=(report.efforts[c.effort]||0)>=c.output;
        const unsupported=c.model.includes('coder-next') && !['off','default'].includes(c.effort);
        const reason=archived?'Archived harness · choose a current suite to run.':invalid?'Thinking must leave room for output.':!report.available?'Codex CLI missing.':
            val('ev-scope')==='Selected model' && (!model.available||!model.installed||unsupported)?'Configuration unavailable.':'';
        $('ev-estimate').textContent=reason || label(c)+' · '+val('ev-repeat')+' per setting';
        $('ev-plan').querySelector('h2').textContent=v2?'Plan KI Benchmark trials':'Run Budget analysis';
        $('ev-queue').disabled=!!reason || !$('ev-consent').checked;
    }
    function history() {
        $('ev-pause').textContent=report.paused?'Resume queue':'Pause after current trial';
        $('ev-history').innerHTML=report.runs.map(r=>row(
            `<button data-result="${r.id}">${esc(short(r.config.model))}</button> ${esc(label(r.config))}<br>
             <small>${esc(cohortName(r))} · ${esc(r.track)} · ${esc(date(r.due))} · ${esc(r.waiting||r.error||'')}</small>`,
            esc(r.status==='complete' ? 'Automated '+points(automaticScore(r))+
                (Number.isInteger(r.selected_round)?' · Attempt '+(r.selected_round+1)+' of '+r.rounds:'')+
                (Number.isFinite(r.human)?' · Your grade '+fmt(r.human)+' · Combined '+points(r.score):' · Ungraded') : r.status) + (['queued','running'].includes(r.status)?
                ` <button data-cancel="${r.id}">Cancel</button>` : ''))).join('')||empty('No evaluations yet.');
    }
    let refreshId=0;
    async function refresh(){
        const id=++refreshId;
        const next=await evaluationReport(report);
        if(!page.isConnected || id!==refreshId)return;
        report=next;
        for(const c of evaluationCohorts(next)){
            const known=cohorts.find(o=>o.version===c.version && o.harness===c.harness);
            if(known)known.count=c.count;
        }
        draw(); history();
    }
    page.onchange=e=>{
        if(e.target.id==='ev-search')return;
        if (e.target.id!=='ev-consent' && e.target.id!=='ev-ac') $('ev-consent').checked=false;
        if(['ev-track','ev-mode'].includes(e.target.id)){
            baseline=null;
            if(!stats(config()).n) useRun(recent().find(r=>r.config.model===modelId));
        }
        if(e.target.id==='ev-tested')useRun(recent().find(r=>r.id===e.target.value));
        draw();
    };
    page.onclick=async event=>{
        const b=event.target.closest('button');
        if(!b || b.disabled)return;
        const d=b.dataset;
        if (d.view) { setView(d.view); return; }
        if (d.model || d.compare || d.context || d.suite!==undefined) $('ev-consent').checked=false;
        if(d.suite!==undefined){
            suiteIndex=+d.suite;
            baseline=null;
            $('ev-sampling').value=current().version==='ki-benchmark-2.1'?'standard':'baseline';
            useRun(recent().find(r=>r.config.model===modelId));
            draw();
            return;
        }
        if(d.model){
            if(modelId!==d.model) baseline=null;
            modelId=d.model;
            useRun(recent().find(r=>r.config.model===modelId));
            draw();
            $('ev-filter').scrollIntoView({block:'nearest'});
            return;
        }
        if(b.id==='ev-clear'){
            $('ev-search').value='';
            filterModels();
            $('ev-search').focus();
            return;
        }
        if(d.compare){
            baseline=null;
            modelId=d.compare;
            $('ev-search').value='';
            draw();
            $('ev-filter').scrollIntoView({block:'start'});
            return;
        }
        if(d.context){$('ev-context').value=d.context;$('ev-effort').value=d.effort;draw();return;}
        if(b.id==='ev-pin'){baseline=baseline?null:config();draw();return;}
        b.disabled=true;
        try{
            if(b.id==='ev-refresh'){await refresh();return;}
            if(d.result){
                const r=await api('evaluations/'+d.result);
                if(!page.isConnected)return;
                const box=$('ev-details');
                const chosen=r.selected_round??r.attempts.length-1;
                const memory=r.memory;
                const gib=n=>Number.isFinite(n)?(n/1024).toFixed(2)+' GiB':'N/A';
                const peak=memory?.peak;
                const pressure=({1:'normal',2:'warning',4:'critical'})[peak?.pressure]??'N/A';
                const diagnostic=memory?'<p>System GPU · peak allocated '+gib(peak.gpu_allocated_mib)+
                    ' · peak in use '+gib(peak.gpu_used_mib)+' · pressure '+pressure+
                    ' · swap before '+gib(memory.before.swap_mib)+' · peak '+gib(peak.swap_mib)+'</p>'+
                    '<p>Output cap reached on '+r.turns.filter(t=>t.finish==='length').length+
                    ' turns · repetition detected on '+r.turns.filter(t=>t.repetition?.loop).length+' turns</p>':'';
                const submission=index=>{
                    let artifact;
                    const a=r.attempts[index];
                    if(!a?.checks?.submission)return '';
                    try{artifact=JSON.parse(a.answer.replace(/^`{3}(?:json)?\s*|\s*`{3}$/gi,''));}catch{return '';}
                    return '<details><summary>View submission · attempt '+(index+1)+'</summary>'+
                        ['spec','code','tests','qa'].map(k=>'<h4>'+k+'</h4><pre>'+esc(artifact[k]||'')+'</pre>').join('')+'</details>';
                };
                box.hidden=false;
                box.innerHTML='<h2>'+esc(short(r.config.model))+' · '+esc(label(r.config))+'</h2>'+
                    diagnostic+
                    (r.status==='complete'?'<p>Selected attempt '+(chosen+1)+' of '+r.attempts.length+
                    ' · Automated '+points(r.attempts[chosen]?.score)+' · Latest '+points(r.attempts.at(-1)?.score)+'</p>':'')+
                    submission(chosen)+(r.retained_round!=null && r.retained_round!==chosen?submission(r.retained_round):'')+
                    (r.status==='complete' && r.human==null?`<label>Operator grade · 0–100<input type="number" min="0" max="100" id="ev-grade"></label><button data-grade="${r.id}">Record grade</button>`:'')+
                    (r.attempts||[]).map((a,i)=>'<h3>Attempt '+(i+1)+' · '+points(a.score)+(i===chosen?' · Selected':'')+'</h3>'+
                        (a.context?.reads?'<p>'+a.context.reads.length+' tool turns · Format '+(a.checks.format?'passed':'failed')+
                        ' · Own tests '+(a.checks['own tests']?'passed':'failed')+'</p>':'')+
                        (a.points?'<p>'+esc('Correctness '+a.points.correctness+'/25 · Defects '+a.points.testing+'/15 · Tools '+a.points.tools+'/10 · Context '+a.points.context+'/10')+'</p>':'')+
                        '<p>'+esc(a.review?.findings||'Review pending')+'</p>').join('')+
                    '<pre>'+esc(pretty(r))+'</pre>';
                box.scrollIntoView({block:'start'});return;
            }
            if(b.id==='ev-queue'){
                const data={...config(),version:current().version,track:val('ev-track'),repeats:+val('ev-repeat'),review:$('ev-consent').checked,ac_only:$('ev-ac').checked,
                    due:val('ev-due')?Date.parse(val('ev-due'))/1000:null,optimize:val('ev-sweep')!=='Selected settings'};
                if(val('ev-scope')!=='Selected model')data.model='*';
                if(data.optimize||data.model==='*'||data.repeats>1){
                    const count=models.filter(m=>m.available && m.installed && (data.model==='*'||m.id===data.model)).reduce((sum,m)=>{
                        const valid=(e,o)=> (report.efforts[e]||0)<o && (!m.id.includes('coder-next')||['default','off'].includes(e));
                        if(!valid(data.effort,data.output))return sum;
                        const variants=data.optimize?report.contexts.length+
                            report.outputs.filter(o=>o!==data.output&&valid(data.effort,o)).length+
                            effortNames.filter(e=>e!==data.effort&&valid(e,data.output)).length:1;
                        return sum+variants*data.repeats;
                    },0);
                    if(!confirm('Queue '+trialsLabel(count)+' with up to '+count*6+' independent Codex reviews?'))return;
                }
                const result=await api('evaluations/queue',data);
                $('ev-consent').checked=false;
                $('ev-message').textContent=result.queued+' queued'+(result.skipped.length?' · Skipped '+result.skipped.join(', '):'');
            }else if(b.id==='ev-pause')await api('evaluations/'+(report.paused?'resume':'pause'),{});
            else if(d.cancel)await api('evaluations/cancel',{id:d.cancel});
            else if(d.grade){
                await api('evaluations/grade',{id:d.grade,score:$('ev-grade').valueAsNumber});
                $('ev-details').hidden=true;
            }
            await refresh();
        }catch(err){notice(err.message);}
        finally{b.disabled=false;if(page.isConnected)draw();}
    };
    draw();history();
    const timer=setInterval(()=>{
        if(!page.isConnected){clearInterval(timer);return;}
        if(!document.hidden && report.runs.some(r=>['running','queued','cancelling'].includes(r.status)))
            refresh().catch(err=>notice(err.message));
    },5000);
}
