'use strict';

(() => {
    const storageKey = 'ki.appearance';
    const choices = {system: 'System', light: 'Light', dark: 'Dark'};
    let mode = 'system';

    function apply(value) {
        mode = Object.hasOwn(choices, value) ? value : 'system';
        document.documentElement.dataset.appearance = mode;
        for (const select of document.querySelectorAll('ki-appearance select')) select.value = mode;
    }

    try { apply(localStorage.getItem(storageKey)); } catch { apply('system'); }
    window.addEventListener('storage', event => {
        if (event.key === storageKey || event.key === null) apply(event.newValue);
    });

    customElements.define('ki-appearance', class extends HTMLElement {
        connectedCallback() {
            if (this.firstChild) return;
            const select = document.createElement('select');
            const label = document.createElement('label');
            label.append('Appearance', select);
            for (const [value, name] of Object.entries(choices)) select.add(new Option(name, value));
            select.value = mode;
            select.addEventListener('change', () => {
                apply(select.value);
                try { localStorage.setItem(storageKey, mode); } catch { /* Session-only preference. */ }
            });
            this.append(label);
        }
    });
})();
