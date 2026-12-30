'use strict';

const kiAuth = {
    authenticated: false,

    async unlock(key) {
        const response = await fetch('/api/v1/auth/session', {
            method: 'POST',
            headers: {Authorization: 'Bearer ' + key.trim()}
        });
        if (!response.ok) {
            const body = await response.json();
            throw Error(body.error || 'KI sign-in failed');
        }
        this.authenticated = true;
        sessionStorage.removeItem('kiKey');
    },

    async prepare() {
        const fragment = location.hash.startsWith('#key=') ? location.hash.slice(5) : '';
        const previousKey = fragment || sessionStorage.getItem('kiKey');
        if (fragment) history.replaceState(null, '', location.pathname + location.search);
        if (previousKey) {
            try {
                await this.unlock(previousKey);
                return;
            } catch {
                sessionStorage.removeItem('kiKey');
            }
        }
        const status = await fetch('/api/v1/auth/session');
        if (status.ok) this.authenticated = (await status.json()).authenticated;
    },

    async lock() {
        const response = await fetch('/api/v1/auth/lock', {method:'POST'});
        if (!response.ok && response.status !== 401) throw Error('Unable to lock this browser. Try again.');
        this.authenticated = false;
    }
};
