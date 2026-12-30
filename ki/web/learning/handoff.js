'use strict';

const statusElement = document.querySelector('#status');
const continueButton = document.querySelector('#continue');

async function post(path, body) {
    const response = await fetch('/api/v1/learning/' + path, {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
    });
    const data = await response.json();
    if (!response.ok) throw Error(data.error || 'KI Learning is temporarily unavailable.');
    return data;
}

async function handoff() {
    await kiAuth.prepare();
    if (!kiAuth.authenticated) throw Error('Sign in to KI Services, then reopen KI Learning.');
    const {library} = await post('open', {});
    const key = 'ki-learning-study-v1/' + library;
    let study = JSON.parse(localStorage.getItem(key));
    while (study?.pending?.length) {
        statusElement.textContent = 'Syncing saved activity · ' + study.pending.length + ' remaining';
        const batch = study.pending.slice(0, 50);
        await post('sync', {library, after:study.cursor, events:batch});
        const acknowledged = new Set(batch.map(event => event.id));
        study = JSON.parse(localStorage.getItem(key));
        study.pending = study.pending.filter(event => !acknowledged.has(event.id));
        localStorage.setItem(key, JSON.stringify(study));
    }
    statusElement.textContent = 'Opening KI Learning…';
    const destination = await post('open', {});
    location.replace(destination.url);
}

function start() {
    continueButton.hidden = true;
    handoff().catch(error => {
        statusElement.textContent = error.message + ' Study activity stays in this browser until it is confirmed by the service.';
        continueButton.hidden = false;
    });
}
continueButton.onclick = start;
start();
