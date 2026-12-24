'use strict';

const creatorSpecReader = (() => {
    const esc = value => String(value ?? '').replace(/[&<>"']/g, char =>
        ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[char]);

    function renderer() {
        const instance = new marked.Marked();
        instance.use({renderer: {
            html(token) { return '<code>' + esc(token.raw) + '</code>'; },
            image(token) { return esc(token.text || 'Image'); },
            link(token) { return esc(token.text); },
            code(token) {
                if (token.lang?.trim() === 'mermaid') return '<div class="mermaid-block"><pre>' + esc(token.text) + '</pre></div>';
                return '<pre><code>' + esc(token.text) + '</code></pre>';
            }
        }});
        return instance;
    }

    function markdownBody(text) {
        return '<div class="document">' + renderer().parse(text || '') + '</div>';
    }

    async function diagrams(root, version, current, added) {
        const blocks = [...root.querySelectorAll('.mermaid-block')];
        for (const [i, block] of blocks.entries()) {
            if (!block.isConnected || !current()) return;
            const source = block.querySelector('pre').textContent;
            try {
                if (source.length > 12000 || /<|%%\{|\b(?:click|style|classDef|linkStyle)\b|url\s*\(|https?:|@\{/i.test(source)) {
                    throw Error('The diagram uses unsupported styling, links or directives.');
                }
                mermaid.initialize({startOnLoad:false, securityLevel:'strict', suppressErrorRendering:true,
                    theme:'neutral', flowchart:{htmlLabels:false}});
                const {svg} = await mermaid.render('creator-diagram-' + version + '-' + i, source);
                if (!current() || !block.isConnected) return;
                const url = URL.createObjectURL(new Blob([svg], {type:'image/svg+xml'}));
                added(url);
                const img = document.createElement('img');
                img.src = url;
                img.alt = 'Diagram';
                const fallback = document.createElement('details');
                const label = document.createElement('summary');
                label.textContent = 'Mermaid source';
                fallback.append(label, block.querySelector('pre'));
                block.append(img, fallback);
            } catch (err) {
                if (!block.isConnected || !current()) continue;
                const msg = document.createElement('p');
                msg.className = 'error';
                msg.textContent = 'Diagram could not be rendered. The source is below.';
                block.prepend(msg);
            }
        }
    }

    return {markdownBody, diagrams};
})();
