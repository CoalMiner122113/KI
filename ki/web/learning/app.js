'use strict';

const view = document.querySelector('#view');
const status = document.querySelector('#status');
const steps = ['lesson', 'visual', 'quiz', 'cards', 'history'];
const labels = {lesson:'Lesson', visual:'Exercise', quiz:'Quiz', cards:'Flashcards', history:'History'};
const phases = {intake:'Preparing a question', question:'Questionnaire', ready:'Learning goal',
    plan:'Drafting course plan', 'plan-review':'Reviewing plan', draft:'Generating material',
    'module-review':'Reviewing material', published:'Ready to study', blocked:'Needs a retry',
    'issue-review':'Checking report', reviewed:'Reviewed', corrected:'Corrected', superseded:'Superseded'};
const ratings = ['Again', 'Hard', 'Good', 'Easy'];
const reviewDays = [1, 2, 4, 7];
let route = {screen:'library'};
let workspace;
let courses;
let selection;
let rendering = 0;
let refreshKey = '';
let store = {cursor:0, events:[], pending:[]};
let library;
let storageError;
let writing = false;
let synchronizing;

function element(tag, text, ...children) {
    const node = document.createElement(tag);
    if (text !== null) node.textContent = text;
    node.append(...children);
    return node;
}

function button(label, run, primary = false) {
    const node = element('button', label);
    node.type = 'button';
    if (primary) node.className = 'primary';
    node.onclick = async () => {
        node.disabled = true;
        status.textContent = '';
        try { await run(); } catch (error) { status.textContent = error.message; }
        finally { node.disabled = false; }
    };
    return node;
}

function panel(...children) {
    const node = element('section', null, ...children);
    node.className = 'panel';
    return node;
}

function actions(...children) {
    const node = element('div', null, ...children);
    node.className = 'actions';
    return node;
}

function form(label, submit, {value = '', multiline = false, type = 'text', optional = false, length = 1200} = {}) {
    const node = element('form', null);
    const field = element(multiline ? 'textarea' : 'input', null);
    if (!multiline) field.type = type;
    field.value = value;
    field.required = !optional;
    field.maxLength = length;
    const fieldLabel = element('label', label, field);
    const send = element('button', submit.label);
    send.className = 'primary';
    node.append(fieldLabel, send);
    node.onsubmit = async event => {
        event.preventDefault();
        status.textContent = '';
        send.disabled = true;
        writing = true;
        try { await submit.run(field.value); }
        catch (error) { status.textContent = error.message; }
        finally { send.disabled = false; writing = false; }
    };
    return node;
}

async function api(path, data) {
    const response = await fetch('/api/v1/learning/' + path, data === undefined ? {} : {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok) {
        if (response.status === 401) { kiAuth.authenticated = false; signIn(); }
        throw Error(result.error || 'KI Learning request failed');
    }
    return result;
}

function syncStatus(message) {
    const pending = store.pending.length;
    document.querySelector('#study-sync').textContent = !kiAuth.authenticated ? '' :
        storageError ? 'Study storage unavailable' :
        (pending ? pending + ' saved locally · ' : '') + message;
}

function persist(next) {
    localStorage.setItem('ki-learning-study-v1/' + library, JSON.stringify(next));
    store = next;
    syncStatus('Syncing…');
}

function loadStudy() {
    store = {cursor:0, events:[], pending:[]};
    storageError = null;
    try {
        const saved = localStorage.getItem('ki-learning-study-v1/' + library);
        if (saved) store = JSON.parse(saved);
    } catch (error) { storageError = error; }
}

function studyEvents() {
    return [...new Map([...store.events, ...store.pending].map(event => [event.id, event])).values()]
        .sort((a, b) => a.time - b.time || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
}

function record(pack, kind, item, value) {
    if (storageError) throw Error('Browser study storage could not be opened.');
    const event = {id:crypto.randomUUID().replaceAll('-', ''), course:pack.course,
        module:pack.module, revision:pack.revision, time:Date.now(), kind, item, value};
    persist({...store, pending:[...store.pending, event]});
    void sync().catch(() => {}); // syncStatus reports pending events and failures.
}

function sync() {
    if (!synchronizing) synchronizing = (async () => {
        if (storageError) throw storageError;
        let more;
        do {
            const sent = store.pending.slice(0, 50);
            const response = await api('sync', {library, after:store.cursor, events:sent});
            if (response.library !== library) throw Error('This Mac has a different learning library.');
            const acknowledged = new Set(sent.map(event => event.id));
            const events = new Map(store.events.map(event => [event.id, event]));
            for (const event of response.events) events.set(event.id, event);
            // Keep acknowledged events visible even when their server page is still ahead.
            for (const event of sent) if (!events.has(event.id)) events.set(event.id, event);
            persist({cursor:response.cursor, events:[...events.values()],
                pending:store.pending.filter(event => !acknowledged.has(event.id))});
            more = response.more || store.pending.length > 0;
        } while (more);
        syncStatus('Progress synced');
    })().catch(error => {
        syncStatus('Sync interrupted');
        throw error;
    }).finally(() => { synchronizing = null; });
    return synchronizing;
}

function go(screen, details = {}) {
    route = {screen, ...details};
    refreshKey = '';
    return render();
}

function course(id) { return go('course', {id}); }

function signIn() {
    rendering++;
    status.textContent = '';
    document.querySelector('#study-sync').textContent = '';
    document.querySelectorAll('dialog').forEach(dialog => dialog.remove());
    document.querySelector('#nav').hidden = true;
    view.replaceChildren(element('h1', 'KI Learning'),
        panel(form('KI operator key', {label:'Unlock', run:async key => {
            await kiAuth.unlock(key);
            await activate();
        }}, {type:'password'})));
}

function resumePanel() {
    const events = studyEvents();
    const resume = events.findLast(item => item.kind === 'resume' &&
        courses.some(course => course.id === item.course && course.modules.some(mod => mod.module === item.module)));
    if (!resume) return null;
    const current = courses.find(item => item.id === resume.course);
    const lesson = current.modules.find(item => item.module === resume.module);
    const corrected = lesson.revision > resume.revision;
    const deadlines = new Map(events.filter(item => item.kind === 'card').map(item =>
        [[item.course, item.module, item.item].join('/'), item.time + reviewDays[item.value] * 86400000]));
    let dueCount = 0;
    for (const course of courses) for (const mod of course.modules) for (const id of mod.cards || []) {
        if ((deadlines.get([course.id, mod.module, id].join('/')) || 0) <= Date.now()) dueCount++;
    }
    const next = current.modules.find(mod => mod.module > resume.module);
    const block = panel(element('small', current.title), element('h2', lesson.title),
        element('p', 'Last step · ' + labels[resume.item] + ' · Revision ' + resume.revision),
        ...(corrected ? [notice('Corrected revision ' + lesson.revision + ' · ' + lesson.correction)] : []),
        actions(button(corrected ? 'Open corrected revision' : 'Continue studying',
            () => openModule(current.id, lesson.module, resume.item), true),
        button(dueCount + (dueCount === 1 ? ' card due' : ' cards due'), () => go('reviews'))),
        ...(next ? [button('Next module · ' + next.title, () => openModule(current.id, next.module))] : []));
    block.classList.add('resume');
    return block;
}

function libraryScreen() {
    const cards = element('div', null, ...workspace.courses.map(item => panel(
        element('h2', item.title), element('p', phases[item.phase] || item.phase),
        button('Open course', () => course(item.id))
    )));
    cards.className = 'grid';
    const create = async topic => course((await api('new', {topic})).id);
    const resume = resumePanel();
    const main = [element('h1', resume ? 'Continue learning' : 'What do you want to learn?')];
    if (resume) main.push(resume);
    if (workspace.courses.length) main.push(element('h2', 'Your courses'), cards);
    const questionnaire = panel(
        form('Topic', {label:'Start questionnaire', run:create}, {multiline:true, length:600}),
        button('Start with AI runtimes and training', () => create(workspace.seed))
    );
    if (resume) main.push(element('details', null, element('summary', 'Start a course'), questionnaire));
    else main.splice(1, 0, questionnaire);
    return main;
}

function retry(id, path = 'retry') {
    return async () => { await api(path, {id}); await render(); };
}

function courseScreen(current) {
    const nodes = [button('All courses', () => go('library')),
        element('h1', current.plan?.title || current.topic),
        element('p', phases[current.phase] || current.phase)];
    if (current.phase === 'question') {
        const question = current.answers.length;
        nodes.push(panel(element('small', 'Question ' + (question + 1) + ' of 3'),
            form(current.question, {label:'Continue', run:async answer => {
                await api('answer', {id:current.id, question, answer});
                await render();
            }}, {multiline:true, optional:true}),
            button('Skip question', async () => {
                await api('answer', {id:current.id, question, answer:''}); await render();
            })));
    }
    if (current.phase === 'ready') {
        nodes.push(panel(form('Confirm your learning goal', {label:'Generate course', run:async goal => {
            await api('generate', {id:current.id, goal}); await render();
        }}, {value:current.goal, multiline:true})));
    }
    if (current.phase === 'blocked') nodes.push(panel(element('p', current.error), button('Retry', retry(current.id))));
    if (current.plan) {
        const available = new Map(courses.find(item => item.id === current.id).modules.map(item => [item.module, item]));
        const activity = studyEvents().filter(item => item.course === current.id);
        nodes.push(...current.plan.modules.map((item, index) => {
            const published = available.get(index);
            const finished = new Set(activity.filter(event => event.module === index && event.kind === 'quiz' &&
                published?.quiz.includes(event.item)).map(event => event.item)).size;
            return panel(element('h2', item.title), element('p', item.objective),
                element('small', item.minutes + ' min · ' + (published
                    ? finished + ' of ' + published.quiz.length + ' questions attempted' : 'Preparing')),
                ...(item.prerequisite ? [element('p', item.prerequisite)] : []),
                ...(published?.warning ? [notice('Reported error: ' + published.warning)] : []),
                ...(published ? [actions(button('Study module', () => openModule(current.id, index), true))] : []));
        }));
    }
    if (current.issues.length) nodes.push(element('h2', 'Reported issues'), ...current.issues.map(issue =>
        panel(element('p', issue.value), element('small', phases[issue.phase] || issue.phase),
            ...(issue.finding ? [element('p', issue.finding)] : []),
            ...(issue.error ? [element('p', issue.error), button('Retry review', retry(issue.id, 'retry-issue'))] : []))));
    if (current.records.length) {
        const history = element('details', null, element('summary', 'Generation and review history'));
        history.append(...current.records.map(item => element('p',
            [phases[item.stage] || item.stage, item.model, item.context_limit && item.context_limit + ' tokens',
                item.finding].filter(Boolean).join(' · '))));
        nodes.push(history);
    }
    return nodes;
}

function notice(text) {
    const node = element('p', text);
    node.className = 'notice';
    return node;
}

async function openModule(id, index, position, item) {
    const pack = await api('module/' + id + '/' + index);
    const previous = studyEvents().findLast(event => event.course === id && event.module === index && event.kind === 'resume');
    let step = position || previous?.item || 'lesson';
    if (step === 'visual' && !pack.visual) step = 'lesson';
    record(pack, 'resume', step, 0);
    selection = {pack, step, item};
    return go('study', {id, index});
}

function report(pack, item) {
    const dialog = element('dialog', null, element('h2', 'Report a factual issue'),
        form('What needs correcting?', {label:'Save report', run:async value => {
            record(pack, 'issue', item, value);
            dialog.close();
            status.textContent = 'Issue saved for AI review.';
        }}, {multiline:true}),
        button('Cancel', () => dialog.close()));
    dialog.addEventListener('close', () => dialog.remove(), {once:true});
    document.body.append(dialog);
    dialog.showModal();
}

function exercise(visual) {
    const result = element('div', null);
    const deck = element('div', null, element('h2', visual.title), element('p', visual.intro), result);
    const live = element('p', '');
    live.setAttribute('role', 'status');
    if (visual.kind === 'steps') {
        let index = 0;
        const previous = button('Previous', () => { if (index > 0) { index--; draw(); } });
        const next = button('Next', () => { if (index < visual.entries.length - 1) { index++; draw(); } });
        function draw() {
            live.textContent = 'Step ' + (index + 1) + ' of ' + visual.entries.length + '. ' +
                visual.entries[index].label + '. ' + visual.entries[index].detail;
            previous.setAttribute('aria-disabled', String(index === 0));
            next.setAttribute('aria-disabled', String(index === visual.entries.length - 1));
        }
        result.append(live, actions(previous, next));
        draw();
    } else if (visual.kind === 'compare') {
        const select = element('select', null, ...visual.entries.map(item => element('option', item.label)));
        const meter = element('meter', '');
        meter.max = Math.max(1, ...visual.entries.map(item => item.value));
        meter.setAttribute('aria-label', 'Illustrative value');
        function draw() {
            const item = visual.entries[select.selectedIndex];
            meter.value = item.value;
            live.textContent = item.label + ' · ' + item.value + '. ' + item.detail;
        }
        select.onchange = draw;
        result.append(element('label', 'Compare cases', select), meter, live);
        draw();
    } else {
        const options = [...visual.entries].sort((a, b) => a.detail.localeCompare(b.detail));
        for (const item of visual.entries) {
            const select = element('select', null, element('option', 'Choose a match'),
                ...options.map(option => element('option', option.detail)));
            select.onchange = () => {
                live.textContent = select.selectedIndex === 0 ? '' :
                    (options[select.selectedIndex - 1].label === item.label ? 'Correct match.' : 'Try another match.');
            };
            result.append(element('label', item.label, select));
        }
        result.append(live);
    }
    return deck;
}

function quiz(pack) {
    return pack.quiz.map(question => {
        const feedback = element('p', '');
        feedback.setAttribute('role', 'status');
        const lesson = button('Review ' + pack.sections[question.section].title, () => {
            selection.step = 'lesson';
            record(pack, 'resume', 'lesson', 0);
            render();
            document.querySelector('#section-' + question.section)?.scrollIntoView();
        });
        lesson.hidden = true;
        const check = index => {
            record(pack, 'quiz', question.id, index);
            feedback.textContent = (index === question.correct ? 'Correct. ' : 'Incorrect. ') + question.explanation;
            lesson.hidden = index === question.correct;
        };
        const previous = studyEvents().findLast(event => event.course === pack.course && event.module === pack.module &&
            event.kind === 'quiz' && event.item === question.id);
        if (previous) {
            feedback.textContent = (previous.value === question.correct ? 'Correct. ' : 'Incorrect. ') + question.explanation;
            lesson.hidden = previous.value === question.correct;
        }
        return panel(element('h2', question.prompt),
            ...(!previous && pack.review?.includes(question.id) ? [notice('Updated question · review again')] : []), actions(
            ...question.choices.map((choice, index) => button(choice, () => check(index)))),
            feedback, lesson, actions(button('Report issue', () => report(pack, question.id))));
    });
}

function due(pack, card) {
    const rated = studyEvents().findLast(item => item.course === pack.course && item.module === pack.module &&
        item.kind === 'card' && item.item === card.id);
    return rated ? rated.time + reviewDays[rated.value] * 86400000 : 0;
}

function cardUI(pack, card, onRating) {
    const back = element('p', card.back);
    back.hidden = true;
    const rating = actions(...ratings.map((label, index) => button(label, () => {
        record(pack, 'card', card.id, index);
        status.textContent = 'Review scheduled for ' + new Date(due(pack, card)).toLocaleDateString();
        onRating?.();
    })));
    rating.hidden = true;
    return panel(element('h2', card.front),
        ...(due(pack, card) === 0 && pack.review?.includes(card.id) ? [notice('Updated flashcard · review again')] : []),
        button('Reveal answer', () => {
        back.hidden = false;
        rating.hidden = false;
    }), back, rating);
}

async function attemptHistory(pack, node) {
    const attempts = studyEvents().filter(item => item.course === pack.course && item.module === pack.module && item.kind === 'quiz');
    const versions = new Map([[pack.revision, pack]]);
    for (const revision of new Set(attempts.map(item => item.revision))) {
        if (!versions.has(revision)) versions.set(revision,
            await api('module/' + pack.course + '/' + pack.module + '/' + revision));
    }
    for (const item of attempts.reverse()) {
        const version = versions.get(item.revision);
        const question = version.quiz.find(question => question.id === item.item);
        if (question) node.append(panel(element('h2', question.prompt), element('p',
            question.choices[item.value] + ' · ' + (question.correct === item.value ? 'Correct' : 'Incorrect')),
            element('small', 'Revision ' + item.revision + ' · ' + new Date(item.time).toLocaleString())));
    }
    if (!attempts.length) node.append(element('p', 'No quiz attempts yet.'));
}

function studyScreen() {
    const {pack, step, item} = selection;
    const controls = actions(...steps.filter(name => name !== 'visual' || pack.visual).map(name => {
        const node = button(labels[name], () => {
            record(pack, 'resume', name, 0);
            selection.step = name;
            selection.item = null;
            return render();
        });
        node.setAttribute('aria-current', String(name === step));
        return node;
    }));
    const nodes = [button('Course outline', () => course(pack.course)), element('h1', pack.title),
        element('p', pack.objective), element('small', 'Revision ' + pack.revision), controls];
    const latest = courses?.find(course => course.id === pack.course)?.modules.find(item => item.module === pack.module);
    if (latest?.warning) nodes.push(notice('Reported error: ' + latest.warning));
    if (latest?.revision > pack.revision) {
        const open = button('Open corrected revision ' + latest.revision, () => openModule(pack.course, pack.module, step));
        open.className = 'correction';
        nodes.push(open);
    }
    if (pack.correction) nodes.push(notice('Correction: ' + pack.correction));
    if (step === 'lesson') {
        pack.sections.forEach((section, index) => {
            const paragraph = element('p', section.text);
            paragraph.className = 'lesson-text';
            const block = panel(element('h2', section.title), paragraph);
            block.id = 'section-' + index;
            nodes.push(block);
        });
        if (pack.sources.length) {
            const references = panel(element('h2', 'References'));
            for (const source of pack.sources) {
                const link = element('a', source.title);
                link.href = source.url;
                link.rel = 'noreferrer';
                references.append(element('p', null, link), element('p', source.note));
            }
            nodes.push(references);
        }
        nodes.push(button('Report lesson issue', () => report(pack, 'lesson')));
    } else if (step === 'visual' && pack.visual) {
        nodes.push(panel(exercise(pack.visual), button('Report exercise issue', () => report(pack, 'visual'))));
    } else if (step === 'quiz') nodes.push(...quiz(pack));
    else if (step === 'cards') nodes.push(...pack.cards.filter(card => !item || item === card.id).map(card => cardUI(pack, card)));
    else if (step === 'history') {
        const history = element('section', null);
        void attemptHistory(pack, history).catch(error => history.append(element('p', error.message)));
        nodes.push(history);
    }
    return nodes;
}

async function reviewScreen() {
    await sync();
    const packages = await Promise.all(courses.flatMap(course => course.modules.map(item =>
        api('module/' + course.id + '/' + item.module))));
    const result = packages.flatMap(pack => pack.cards.filter(card => due(pack, card) <= Date.now())
        .map(card => panel(element('p', pack.title), cardUI(pack, card, () => render()))));
    const resume = studyEvents().findLast(item => item.kind === 'resume' &&
        packages.some(pack => pack.course === item.course && pack.module === item.module));
    return [element('h1', 'Review queue'), ...(result.length ? result : [
        element('p', 'No flashcards are due.'), actions(
            ...(resume ? [button('Return to lesson', () => openModule(resume.course, resume.module, 'lesson'), true)] : []),
            button('Back to courses', () => go('library')))])];
}

function deviceScreen() {
    const step = (title, ...children) => {
        const node = element('section', null, element('h2', title), ...children);
        node.className = 'ki-device';
        return node;
    };
    const pairing = element('div', null,
        step('1 · Learning host', form('Private HTTPS hostname', {label:'Save hostname', run:async host => {
            await api('devices/host', {host});
            await render();
            status.textContent = 'Private hostname saved.';
        }}, {value:workspace.deviceHost, optional:true, length:253})),
        step('2 · Private route', element('p', workspace.deviceHost ? 'Check the proxy for ' + workspace.deviceHost + '.' :
            'Set the private hostname before connecting the phone.'),
            element('p', 'Forward only /learning-device/v1/ through the private HTTPS proxy. Preserve the hostname.')),
        step('3 · Learning access', element('p', 'Read published lessons, sync study progress and report issues. This token works only in KI Learning.')),
        step('4 · Enroll iPhone', element('p', 'The token appears once and expires in 90 days.'),
            form('Device name', {label:'Create enrollment token', run:async label => {
            const device = await api('devices/create', {label});
            const secret = element('dialog', null, element('h2', 'iPhone enrollment token'),
                element('p', 'Enter this token and the private HTTPS address in KI Learning on iPhone.'),
                element('code', device.token), actions(button('Copy token', () => navigator.clipboard.writeText(device.token)),
                button('Done', () => secret.close())));
            secret.addEventListener('close', () => secret.remove(), {once:true});
            document.body.append(secret);
            secret.showModal();
            await render();
        }}, {length:100})));
    pairing.className = 'ki-pair';
    return [element('h1', 'KI Learning on iPhone'), pairing,
        ...(workspace.devices.length ? [element('h2', 'Enrolled devices')] : []),
        ...workspace.devices.map(item => panel(element('h2', item.label),
            element('p', (item.expires * 1000 <= Date.now() ? 'Expired ' : 'Expires ') + new Date(item.expires * 1000).toLocaleDateString()),
            button('Revoke access', async () => {
                if (window.confirm('Revoke access for ' + item.label + '?')) {
                    await api('devices/revoke', {id:item.id}); await render();
                }
            })))];
}

async function render(poll = false) {
    if (!kiAuth.authenticated) return signIn();
    const ticket = ++rendering;
    const screen = route.screen;
    let current;
    if (['library', 'course', 'devices'].includes(screen)) {
        const response = await api('workspace');
        if (ticket !== rendering) return;
        workspace = response;
        courses = workspace.courses;
    } else if (screen === 'reviews' || poll) {
        const response = await api('catalog');
        if (ticket !== rendering) return;
        courses = response.courses;
    }
    if (screen === 'course') current = await api('course/' + route.id);
    if (ticket !== rendering || !kiAuth.authenticated) return;
    const marker = JSON.stringify({route, progress:screen === 'library' ? store.cursor : null, workspace, current, revision:selection?.pack.revision, courses});
    if (poll && (marker === refreshKey || writing || ['TEXTAREA','INPUT','SELECT'].includes(document.activeElement.tagName))) return;
    if (poll && screen === 'study') {
        const latest = courses.find(course => course.id === route.id)?.modules.find(item => item.module === route.index);
        if (latest?.warning) status.textContent = 'Reported error: ' + latest.warning;
        if (latest?.revision > selection.pack.revision && !view.querySelector('.correction')) {
            const open = button('Open corrected revision ' + latest.revision,
                () => openModule(route.id, route.index, selection.step));
            open.className = 'correction';
            view.querySelector('h1').after(open);
        }
        return;
    }
    const nodes = screen === 'library' ? libraryScreen() : screen === 'course' ? courseScreen(current) :
        screen === 'study' ? studyScreen() : screen === 'devices' ? deviceScreen() : await reviewScreen();
    if (ticket !== rendering || !kiAuth.authenticated) return;
    const active = ['study','course'].includes(screen) ? 'library' : screen;
    for (const id of ['library','reviews','devices']) {
        document.getElementById(id).setAttribute('aria-current', String(id === active));
    }
    view.replaceChildren(...nodes);
    refreshKey = marker;
}

async function start() {
    await kiAuth.prepare();
    if (!kiAuth.authenticated) return signIn();
    await activate();
}

async function activate() {
    library = (await api('catalog')).library;
    loadStudy();
    document.querySelector('#nav').hidden = false;
    await sync().catch(() => {});
    await go('library');
}
document.querySelector('#library').onclick = () => go('library').catch(error => { status.textContent = error.message; });
document.querySelector('#reviews').onclick = () => go('reviews').catch(error => { status.textContent = error.message; });
document.querySelector('#devices').onclick = () => go('devices').catch(error => { status.textContent = error.message; });
document.querySelector('#lock').onclick = async () => {
    try { await kiAuth.lock(); signIn(); }
    catch { status.textContent = 'Unable to lock this browser. Try again.'; }
};
void start().catch(error => { status.textContent = error.message; });
window.setInterval(() => {
    if (!kiAuth.authenticated || writing || route.screen === 'reviews' || route.screen === 'devices') return;
    void sync().then(() => render(true)).catch(() => {});
}, 4000);
