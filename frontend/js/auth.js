/**
 * 认证状态管理
 */
const Auth = {
    user: null,
    listeners: [],

    onChange(fn) { this.listeners.push(fn); },
    _emit() { this.listeners.forEach(f => f(this.user)); },

    async init() {
        try {
            const r = await fetch('/api/auth/me', { credentials: 'include' });
            if (r.ok) this.user = await r.json();
        } catch {}
        this._emit();
    },

    async register(username, password, displayName) {
        const r = await fetch('/api/auth/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({
                username, password, display_name: displayName || username,
            }),
        });
        if (!r.ok) {
            const err = await r.json().catch(() => ({}));
            throw new Error(err.detail || '注册失败');
        }
        this.user = await r.json();
        this._emit();
        return this.user;
    },

    async login(username, password) {
        const r = await fetch('/api/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({ username, password }),
        });
        if (!r.ok) {
            const err = await r.json().catch(() => ({}));
            throw new Error(err.detail || '登录失败');
        }
        this.user = await r.json();
        this._emit();
        return this.user;
    },

    async logout() {
        await fetch('/api/auth/logout', {
            method: 'POST',
            credentials: 'include',
        });
        this.user = null;
        this._emit();
    },

    isLoggedIn() { return !!this.user; },
};
