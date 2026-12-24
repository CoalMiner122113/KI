'use strict';

let version = 0;
const urls = new Set();

async function showSpec(markdown) {
    const current = ++version;
    for (const url of urls) URL.revokeObjectURL(url);
    urls.clear();
    const reader = document.getElementById('spec');
    reader.innerHTML = creatorSpecReader.markdownBody(markdown);
    await creatorSpecReader.diagrams(reader, current, () => current === version, url => urls.add(url));
}
