/**
 * API 客户端封装
 * 所有请求带 credentials（cookie 鉴权）
 */
const _fetch = (url, opts = {}) =>
    fetch(url, { credentials: 'include', ...opts });

async function _json(r, defaultMsg) {
    if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        throw new Error(err.detail || defaultMsg || `请求失败 (${r.status})`);
    }
    return r.json();
}

const API = {
    // ============ 哲学家 ============
    async listPhilosophers() {
        return _json(await _fetch('/api/philosophers'), '加载哲学家失败');
    },
    async listPresetTopics() {
        return _json(await _fetch('/api/philosophers/preset-topics'), '加载话题失败');
    },

    // ============ 辩论 ============
    async createDebate(payload) {
        return _json(await _fetch('/api/debates', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        }), '创建辩论失败');
    },
    async listDebates(opts = {}) {
        const q = new URLSearchParams();
        if (opts.sort) q.set('sort', opts.sort);
        if (opts.mode) q.set('mode', opts.mode);
        if (opts.limit) q.set('limit', opts.limit);
        return _json(await _fetch(`/api/debates?${q}`), '加载广场失败');
    },
    async getDebate(id) {
        return _json(await _fetch(`/api/debates/${id}`), '加载辩论失败');
    },
    async likeDebate(id) {
        return _json(await _fetch(`/api/debates/${id}/like`, { method: 'POST' }), '点赞失败');
    },
    async pauseDebate(id) {
        return _json(await _fetch(`/api/stream/debates/${id}/pause`, { method: 'POST' }));
    },
    async resumeDebate(id) {
        return _json(await _fetch(`/api/stream/debates/${id}/resume`, { method: 'POST' }));
    },
    async listUserMessages(id) {
        return _json(await _fetch(`/api/debates/${id}/user-messages`), '加载用户消息失败');
    },
    async postMention(debateId, content, mentions) {
        return _json(await _fetch(`/api/debates/${debateId}/mention`, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content, mentions }),
        }), '发送失败');
    },

    // ============ 话题 ============
    async listTopics(sort = 'latest', q = '') {
        const p = new URLSearchParams({ sort });
        if (q) p.set('q', q);
        return _json(await _fetch(`/api/topics?${p}`), '加载话题失败');
    },
    async getTopic(id) {
        return _json(await _fetch(`/api/topics/${id}`), '加载话题失败');
    },
    async listTopicDebates(id) {
        return _json(await _fetch(`/api/topics/${id}/debates`), '加载辩论失败');
    },
    async createTopic(payload) {
        return _json(await _fetch('/api/topics', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        }), '发布话题失败');
    },
    async followTopic(id) {
        return _json(await _fetch(`/api/topics/${id}/follow`, { method: 'POST' }));
    },

    // ============ 评论 ============
    async listComments(debateId) {
        return _json(await _fetch(`/api/comments/debate/${debateId}`));
    },
    async postComment(payload) {
        return _json(await _fetch('/api/comments', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        }), '评论失败');
    },

    // ============ 个人中心 ============
    async meSummary() {
        return _json(await _fetch('/api/me/summary'));
    },
    async meDebates() { return _json(await _fetch('/api/me/debates')); },
    async meTopics() { return _json(await _fetch('/api/me/topics')); },
    async meComments() { return _json(await _fetch('/api/me/comments')); },
    async myClones() { return _json(await _fetch('/api/clone/mine')); },

    // ============ SSE ============
    runDebate(debateId, callbacks) {
        const es = new EventSource(`/api/stream/debates/${debateId}/run`);
        let gotDone = false;
        es.addEventListener('start', (e) => callbacks.onStart?.(JSON.parse(e.data)));
        es.addEventListener('message_start', (e) => callbacks.onMessageStart?.(JSON.parse(e.data)));
        es.addEventListener('message_delta', (e) => callbacks.onDelta?.(JSON.parse(e.data)));
        es.addEventListener('message_end', (e) => callbacks.onMessageEnd?.(JSON.parse(e.data)));
        es.addEventListener('user_message', (e) => callbacks.onUserMessage?.(JSON.parse(e.data)));
        es.addEventListener('paused', (e) => callbacks.onPaused?.(JSON.parse(e.data)));
        es.addEventListener('error', (e) => {
            if (e.data) {
                try { callbacks.onServerError?.(JSON.parse(e.data)); } catch {}
            }
        });
        es.addEventListener('done', (e) => {
            gotDone = true;
            callbacks.onDone?.(JSON.parse(e.data));
            es.close();
        });
        es.onerror = () => { if (!gotDone) callbacks.onError?.(); es.close(); };
        return es;
    },

    streamCommentReply(commentId, callbacks) {
        const es = new EventSource(`/api/comments/stream/${commentId}/reply`);
        let buffer = '';
        let gotDone = false;
        es.addEventListener('start', (e) => callbacks.onStart?.(JSON.parse(e.data)));
        es.addEventListener('delta', (e) => {
            const d = JSON.parse(e.data);
            buffer += d.delta || '';
            callbacks.onDelta?.(d.delta || '', buffer);
        });
        es.addEventListener('denied', (e) => {
            callbacks.onDenied?.(JSON.parse(e.data));
            es.close();
        });
        es.addEventListener('done', (e) => {
            gotDone = true;
            callbacks.onDone?.(JSON.parse(e.data));
            es.close();
        });
        es.onerror = () => { if (!gotDone) callbacks.onError?.(); es.close(); };
        return es;
    },
};
