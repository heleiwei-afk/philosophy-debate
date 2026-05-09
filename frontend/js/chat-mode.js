/**
 * 群聊模式渲染：哲学家发言 + 用户 @ 追问 + 暂停/继续
 */
const ChatMode = {
    container: null,
    messagesEl: null,
    typingEl: null,
    membersEl: null,
    msgs: {},
    currentDebateId: null,
    participants: [],
    mentions: new Set(),    // 当前选中的 @ 对象
    isPaused: false,
    isDone: false,

    init() {
        this.container = document.getElementById('chat-container');
        this.messagesEl = document.getElementById('chat-messages');
        this.typingEl = document.getElementById('chat-typing');
        this.membersEl = document.getElementById('chat-members');
        this._bindInput();
    },

    reset() {
        this.messagesEl.innerHTML = '';
        this.typingEl.innerHTML = '';
        this.membersEl.innerHTML = '';
        this.msgs = {};
        this.mentions.clear();
        this._updateMentionChips();
        this.isPaused = false;
        this.isDone = false;
    },

    avatar(philo) {
        return philo.avatar_emoji || philo.avatar_text || '?';
    },

    setContext(debateId, participants) {
        this.currentDebateId = debateId;
        this.participants = participants;
        this.renderMembers(participants);
    },

    setStatus({ paused, done }) {
        if (paused !== undefined) this.isPaused = paused;
        if (done !== undefined) this.isDone = done;
        this._updatePauseBtn();
    },

    renderMembers(philosophers) {
        this.membersEl.innerHTML = '';
        philosophers.forEach((p) => {
            const el = document.createElement('div');
            el.className = 'chat-member';
            el.dataset.id = p.id;
            el.innerHTML = `
                <div class="philo-avatar" style="background:${p.color}">${this.avatar(p)}</div>
                <span>${p.name_zh}</span>
            `;
            el.addEventListener('click', () => this._toggleMention(p.id));
            this.membersEl.appendChild(el);
        });
        const countEl = document.getElementById('chat-members-count');
        if (countEl) countEl.textContent = `(${philosophers.length})`;
    },

    highlightMember(id, active) {
        const el = this.membersEl.querySelector(`[data-id="${id}"]`);
        if (el) el.classList.toggle('active', active);
    },

    renderExisting(debate, philosophers, userMessages = []) {
        this.reset();
        this.setContext(debate.id, philosophers);
        const philoMap = Object.fromEntries(philosophers.map(p => [p.id, p]));

        // 合并 philo messages 与 user messages 按 order_index
        const items = [];
        debate.messages.forEach(m => items.push({ kind: 'philo', order: m.order_index, msg: m }));
        userMessages.forEach(u => items.push({ kind: 'user', order: u.order_index, um: u }));
        items.sort((a, b) => a.order - b.order);

        items.forEach(it => {
            if (it.kind === 'user') {
                this.renderUserMessage(it.um);
            } else {
                const p = philoMap[it.msg.philosopher_id];
                if (!p) return;
                const el = this._buildMsg(p);
                el.querySelector('.cm-bubble').textContent = it.msg.content;
                this.messagesEl.appendChild(el);
            }
        });
        this._scrollToBottom();
    },

    showTyping(philosopher) {
        this.typingEl.innerHTML = `<span>【${philosopher.name_zh}】正在输入<span class="typing-dots"></span></span>`;
    },
    clearTyping() { this.typingEl.innerHTML = ''; },

    startMessage(philosopher) {
        this.clearTyping();
        this.highlightMember(philosopher.id, true);
        const el = this._buildMsg(philosopher);
        const bubble = el.querySelector('.cm-bubble');
        bubble.classList.add('streaming');
        this.messagesEl.appendChild(el);
        this.msgs[philosopher.id] = { el, bubble, content: '' };
        this._scrollToBottom();
    },

    appendDelta(philosopherId, delta) {
        const m = this.msgs[philosopherId];
        if (!m) return;
        m.content += delta;
        m.bubble.textContent = m.content;
        this._scrollToBottom();
    },

    endMessage(philosopherId, fullContent) {
        const m = this.msgs[philosopherId];
        if (!m) return;
        m.bubble.classList.remove('streaming');
        m.bubble.textContent = fullContent || m.content;
        this.highlightMember(philosopherId, false);
        // 允许下一位用同名（其实是同哲学家再次发言）创建新气泡
        delete this.msgs[philosopherId];
    },

    renderUserMessage(um) {
        const el = document.createElement('div');
        el.className = 'chat-msg chat-msg-user';
        const userName = um.user?.display_name || um.user?.username || '读者';
        const avatarEmoji = um.user?.avatar_emoji || '?';
        const color = um.user?.avatar_color || '#4a5d8a';
        const mentionTags = (um.mentions || []).map(mid => {
            const p = this.participants.find(x => x.id === mid);
            return p ? `<span class="chat-mention-tag">@${p.name_zh}</span>` : '';
        }).join('');
        el.innerHTML = `
            <div class="philo-avatar" style="background:${color}">${avatarEmoji}</div>
            <div class="cm-body">
                <div class="cm-name">
                    ${userName}
                    <span class="school-tag">读者</span>
                </div>
                <div class="cm-bubble cm-bubble-user">
                    ${mentionTags}
                    <span>${um.content.replace(/</g, '&lt;')}</span>
                </div>
            </div>
        `;
        this.messagesEl.appendChild(el);
        this._scrollToBottom();
    },

    _buildMsg(philosopher) {
        const el = document.createElement('div');
        el.className = 'chat-msg';
        el.innerHTML = `
            <div class="philo-avatar" style="background:${philosopher.color}">${this.avatar(philosopher)}</div>
            <div class="cm-body">
                <div class="cm-name">
                    ${philosopher.name_zh}
                    <span class="school-tag">${philosopher.school || philosopher.category || ''}</span>
                </div>
                <div class="cm-bubble"></div>
            </div>
        `;
        return el;
    },

    _scrollToBottom() {
        this.messagesEl.scrollTop = this.messagesEl.scrollHeight;
    },

    // ============ 用户输入 / @ ============
    _bindInput() {
        const ta = document.getElementById('chat-user-input');
        const sendBtn = document.getElementById('chat-send-btn');
        const picker = document.getElementById('chat-mention-picker');

        ta.addEventListener('input', (e) => {
            // 检测 @ 触发
            const v = ta.value;
            if (v.endsWith('@')) {
                this._showMentionPicker();
            } else {
                picker.style.display = 'none';
            }
            ta.style.height = 'auto';
            ta.style.height = Math.min(ta.scrollHeight, 120) + 'px';
        });

        sendBtn.addEventListener('click', () => this._sendUserMessage());
        ta.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this._sendUserMessage();
            }
        });
    },

    _showMentionPicker() {
        const picker = document.getElementById('chat-mention-picker');
        picker.innerHTML = '';
        this.participants.forEach(p => {
            const chip = document.createElement('button');
            chip.className = 'mention-pick-chip';
            chip.innerHTML = `<span>${this.avatar(p)}</span> ${p.name_zh}`;
            chip.addEventListener('click', () => {
                this._toggleMention(p.id);
                picker.style.display = 'none';
                // 去掉末尾的 @
                const ta = document.getElementById('chat-user-input');
                ta.value = ta.value.replace(/@$/, '');
                ta.focus();
            });
            picker.appendChild(chip);
        });
        picker.style.display = 'flex';
    },

    _toggleMention(philoId) {
        if (this.mentions.has(philoId)) this.mentions.delete(philoId);
        else this.mentions.add(philoId);
        this._updateMentionChips();
    },

    _updateMentionChips() {
        const el = document.getElementById('chat-mention-chips');
        if (!el) return;
        el.innerHTML = '';
        [...this.mentions].forEach(mid => {
            const p = this.participants.find(x => x.id === mid);
            if (!p) return;
            const chip = document.createElement('span');
            chip.className = 'mention-chip';
            chip.innerHTML = `@${p.name_zh} <span class="x">×</span>`;
            chip.querySelector('.x').addEventListener('click', () => {
                this.mentions.delete(mid);
                this._updateMentionChips();
            });
            el.appendChild(chip);
        });
    },

    async _sendUserMessage() {
        if (!Auth.isLoggedIn()) {
            App.toast('请先登录再发言');
            App._openAuthModal('login');
            return;
        }
        if (this.isDone) {
            App.toast('辩论已结束');
            return;
        }
        const ta = document.getElementById('chat-user-input');
        const content = ta.value.trim();
        if (!content) return;
        if (this.mentions.size === 0) {
            App.toast('请先 @ 至少一位哲学家');
            return;
        }

        try {
            const um = await API.postMention(this.currentDebateId, content, [...this.mentions]);
            um.user = Auth.user;  // 本地临时用户信息
            // 立即渲染用户消息
            this.renderUserMessage({
                ...um,
                user: {
                    display_name: Auth.user?.display_name,
                    username: Auth.user?.username,
                    avatar_emoji: Auth.user?.avatar_emoji,
                    avatar_color: Auth.user?.avatar_color,
                },
            });
            ta.value = '';
            ta.style.height = 'auto';
            this.mentions.clear();
            this._updateMentionChips();
            // 告知 App 重启 SSE（让后端去生成回复）
            App._ensureChatStreamRunning();
        } catch (e) {
            App.toast(e.message);
        }
    },

    _updatePauseBtn() {
        const btn = document.getElementById('chat-pause-btn');
        if (!btn) return;
        if (this.isDone) {
            btn.style.display = 'none';
            return;
        }
        btn.style.display = 'inline-flex';
        const txt = document.getElementById('chat-pause-text');
        if (this.isPaused) {
            txt.textContent = '▶ 继续';
            btn.classList.add('paused-state');
        } else {
            txt.textContent = '⏸ 暂停';
            btn.classList.remove('paused-state');
        }
    },
};
