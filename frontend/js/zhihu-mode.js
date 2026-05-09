/**
 * 知乎模式渲染 + 评论
 */
const ZhihuMode = {
    container: null,
    answers: {},
    comments: {},
    aiReplyCount: 0,
    aiReplyLimit: 20,
    currentDebateId: null,

    init() {
        this.container = document.getElementById('zhihu-container');
    },

    reset() {
        this.container.innerHTML = '';
        this.answers = {};
        this.comments = {};
        this.aiReplyCount = 0;
    },

    avatar(philo) {
        return philo.avatar_emoji || philo.avatar_text || '?';
    },

    setDebateId(id) { this.currentDebateId = id; },

    renderExisting(debate, philosophers) {
        this.reset();
        this.currentDebateId = debate.id;
        const philoMap = Object.fromEntries(philosophers.map(p => [p.id, p]));
        debate.messages.forEach((msg) => {
            const p = philoMap[msg.philosopher_id];
            if (!p) return;
            const el = this._buildAnswerCard(p, msg.id);
            el.querySelector('.zhihu-content').textContent = msg.content;
            this.container.appendChild(el);
            this.answers[p.id] = { el, contentEl: el.querySelector('.zhihu-content'), content: msg.content, messageId: msg.id };
        });
    },

    startAnswer(philosopher) {
        const el = this._buildAnswerCard(philosopher, null);
        el.classList.add('streaming');
        const contentEl = el.querySelector('.zhihu-content');
        const caret = document.createElement('span');
        caret.className = 'caret';
        contentEl.appendChild(caret);
        this.container.appendChild(el);
        this.answers[philosopher.id] = { el, contentEl, content: '', caret, messageId: null };
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    },

    appendDelta(philosopherId, delta) {
        const a = this.answers[philosopherId];
        if (!a) return;
        a.content += delta;
        a.contentEl.textContent = a.content;
        if (a.caret) a.contentEl.appendChild(a.caret);
    },

    endAnswer(philosopherId, fullContent) {
        const a = this.answers[philosopherId];
        if (!a) return;
        a.el.classList.remove('streaming');
        a.contentEl.textContent = fullContent || a.content;
    },

    setAiReplyStats(used, limit) {
        this.aiReplyCount = used;
        this.aiReplyLimit = limit;
    },

    async loadComments(debateId) {
        try {
            const list = await API.listComments(debateId);
            this.comments = {};
            this.aiReplyCount = 0;
            list.forEach(c => {
                const arr = this.comments[c.message_id] = this.comments[c.message_id] || [];
                arr.push(c);
                if (c.sender_type === 'philo') this.aiReplyCount++;
            });
            // 给每张 answer 卡片附上 message_id（如果之前是流式生成没有 id）
            // 通过重新拉取 debate
            const debate = await API.getDebate(debateId);
            debate.messages.forEach(m => {
                const a = this.answers[m.philosopher_id];
                if (a && a.messageId == null) {
                    a.messageId = m.id;
                    a.el.dataset.messageId = m.id;
                }
            });
            // 渲染评论区
            Object.values(this.answers).forEach(a => {
                if (a.messageId) this._renderCommentSection(a.el, a.messageId, debateId);
            });
        } catch (e) {
            console.warn('加载评论失败', e);
        }
    },

    _buildAnswerCard(philosopher, messageId) {
        const el = document.createElement('article');
        el.className = 'zhihu-answer';
        if (messageId) el.dataset.messageId = messageId;
        el.dataset.philosopherId = philosopher.id;
        el.innerHTML = `
            <div class="zhihu-author">
                <div class="philo-avatar" style="background:${philosopher.color}">${this.avatar(philosopher)}</div>
                <div class="za-info">
                    <div class="za-name">${philosopher.name_zh}</div>
                    <div class="za-meta">
                        <span>${philosopher.era || ''}</span>
                        ${philosopher.school ? `<span class="dot">·</span><span>${philosopher.school}</span>` : ''}
                        ${philosopher.name_en ? `<span class="dot">·</span><span style="font-style:italic">${philosopher.name_en}</span>` : ''}
                    </div>
                </div>
            </div>
            <div class="zhihu-content"></div>
            <div class="zhihu-footer">
                <span>♥ 赞同 ${Math.floor(Math.random() * 900) + 100}</span>
                <span class="za-comment-toggle" data-action="toggle-comments">💬 评论</span>
                <span>↗ 分享</span>
            </div>
            <div class="za-comments" style="display:none;"></div>
        `;
        return el;
    },

    _renderCommentSection(answerEl, messageId, debateId) {
        const section = answerEl.querySelector('.za-comments');
        const toggleBtn = answerEl.querySelector('[data-action="toggle-comments"]');
        const list = this.comments[messageId] || [];

        toggleBtn.textContent = `💬 评论 ${list.length}`;
        toggleBtn.onclick = () => {
            const visible = section.style.display !== 'none';
            section.style.display = visible ? 'none' : 'block';
        };

        section.innerHTML = '';
        const tops = list.filter(c => !c.parent_comment_id);
        tops.forEach(c => {
            section.appendChild(this._renderOneComment(c, list, messageId, debateId, 0));
        });

        if (Auth.isLoggedIn()) {
            const inputBox = document.createElement('div');
            inputBox.className = 'za-comment-input';
            const remaining = Math.max(0, this.aiReplyLimit - this.aiReplyCount);
            inputBox.innerHTML = `
                <textarea rows="2" placeholder="写下你对这个答案的评论（作者会回复你）..." maxlength="500"></textarea>
                <div class="za-comment-foot">
                    <span class="za-comment-hint">AI 回复剩余 ${remaining}/${this.aiReplyLimit}</span>
                    <button class="mini-btn za-comment-submit">提交评论</button>
                </div>
            `;
            const ta = inputBox.querySelector('textarea');
            inputBox.querySelector('.za-comment-submit').addEventListener('click', async () => {
                const content = ta.value.trim();
                if (!content) return;
                await this._submitComment(debateId, messageId, null, content, section, answerEl);
                ta.value = '';
            });
            section.appendChild(inputBox);
        } else {
            const tip = document.createElement('div');
            tip.className = 'za-comment-login-hint';
            tip.innerHTML = '<a href="#" data-login-hint>登录</a>后可评论并获得哲学家本人回复';
            tip.querySelector('[data-login-hint]').addEventListener('click', (e) => {
                e.preventDefault();
                App._openAuthModal('login');
            });
            section.appendChild(tip);
        }
    },

    _renderOneComment(c, allList, messageId, debateId, depth) {
        const div = document.createElement('div');
        div.className = 'za-comment za-comment-' + c.sender_type;
        div.style.marginLeft = (depth * 24) + 'px';

        const who = c.sender_type === 'philo' && c.philosopher
            ? { name: c.philosopher.name_zh, avatar: c.philosopher.avatar_emoji || c.philosopher.avatar_text || '?', color: c.philosopher.color, tag: '本答案作者' }
            : { name: c.user?.display_name || c.user?.username || '读者', avatar: c.user?.avatar_emoji || '?', color: c.user?.avatar_color || '#4a5d8a', tag: null };

        div.innerHTML = `
            <div class="zc-head">
                <div class="philo-avatar" style="background:${who.color}; width:24px; height:24px; font-size:12px;">${who.avatar}</div>
                <span class="zc-name">${who.name}</span>
                ${who.tag ? `<span class="zc-tag">${who.tag}</span>` : ''}
            </div>
            <div class="zc-body">${c.content.replace(/</g, '&lt;')}</div>
            <div class="zc-actions"></div>
        `;

        if (c.sender_type === 'user' && depth < 2 && Auth.isLoggedIn()) {
            const replyBtn = document.createElement('span');
            replyBtn.className = 'zc-reply-btn';
            replyBtn.textContent = '回复';
            replyBtn.addEventListener('click', () => {
                let existing = div.querySelector('.zc-reply-box');
                if (existing) { existing.remove(); return; }
                const box = document.createElement('div');
                box.className = 'zc-reply-box';
                box.innerHTML = `
                    <textarea rows="2" placeholder="回复..." maxlength="500"></textarea>
                    <button class="mini-btn">发送</button>
                `;
                const section = div.closest('.za-comments');
                const answerEl = div.closest('.zhihu-answer');
                box.querySelector('button').addEventListener('click', async () => {
                    const content = box.querySelector('textarea').value.trim();
                    if (!content) return;
                    await this._submitComment(debateId, messageId, c.id, content, section, answerEl);
                    box.remove();
                });
                div.appendChild(box);
            });
            div.querySelector('.zc-actions').appendChild(replyBtn);
        }

        const children = allList.filter(x => x.parent_comment_id === c.id);
        children.forEach(ch => {
            div.appendChild(this._renderOneComment(ch, allList, messageId, debateId, depth + 1));
        });

        return div;
    },

    async _submitComment(debateId, messageId, parentCommentId, content, sectionEl, answerEl) {
        try {
            const r = await API.postComment({
                debate_id: debateId,
                message_id: messageId,
                parent_comment_id: parentCommentId,
                content,
            });
            this.aiReplyLimit = r.ai_replies_limit;
            sectionEl.style.display = 'block';

            // 重新拉评论列表
            await this.loadComments(debateId);

            if (r.ai_reply_will_trigger) {
                this._streamAiReply(r.comment.id, messageId, debateId, answerEl);
            }
        } catch (e) {
            App.toast(e.message);
        }
    },

    _streamAiReply(userCommentId, messageId, debateId, answerEl) {
        const section = answerEl.querySelector('.za-comments');
        const placeholder = document.createElement('div');
        placeholder.className = 'za-comment za-comment-philo za-streaming';
        placeholder.style.marginLeft = '24px';
        placeholder.innerHTML = `
            <div class="zc-head"><span class="zc-name typing-dots">本答案作者正在回复</span></div>
            <div class="zc-body"></div>
        `;
        section.insertBefore(placeholder, section.querySelector('.za-comment-input'));

        API.streamCommentReply(userCommentId, {
            onDelta: (delta, full) => {
                placeholder.querySelector('.zc-body').textContent = full;
            },
            onDenied: (d) => {
                placeholder.querySelector('.zc-body').textContent = d.message || 'AI 回复已达上限';
                placeholder.classList.remove('za-streaming');
            },
            onDone: async () => {
                placeholder.classList.remove('za-streaming');
                this.aiReplyCount++;
                await this.loadComments(debateId);
            },
            onError: () => {
                placeholder.querySelector('.zc-body').textContent = '[回复中断]';
                placeholder.classList.remove('za-streaming');
            },
        });
    },
};
