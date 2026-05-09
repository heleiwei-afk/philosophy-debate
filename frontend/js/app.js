/**
 * 主应用：路由、状态、页面加载
 */
const App = {
    philosophers: [],
    philoMap: {},
    presetTopics: [],
    selectedIds: new Set(),
    mode: 'zhihu',
    debateStyle: 'sibian',
    currentEra: 'all',
    currentDebate: null,
    currentSSE: null,

    async init() {
        ZhihuMode.init();
        ChatMode.init();

        this._renderStarfield();
        this._bindNav();
        this._bindComposer();
        this._bindDebateActions();
        this._bindTopicComposer();
        this._bindSquareTabs();
        this._bindAuth();
        this._bindMeTabs();
        this._bindChatControls();
        this._bindMobileNav();
        this._bindVisibility();

        Auth.onChange((user) => {
            this._renderAuthNav(user);
            this._refreshMeIfActive();
        });
        await Auth.init();

        try {
            const [philos, topics] = await Promise.all([
                API.listPhilosophers(),
                API.listPresetTopics(),
            ]);
            this.philosophers = philos;
            this.philoMap = Object.fromEntries(philos.map(p => [p.id, p]));
            this.presetTopics = topics;

            this._renderPresetTopics();
            this._renderEraTabs();
            this._renderPhilosopherGrid();
            this._defaultSelect();
            this._renderHomePresets();
            this._renderHomePhilos();
            this._renderHomeLatest();
        } catch (e) {
            console.error(e);
            this.toast('加载失败：' + e.message);
        }

        window.addEventListener('hashchange', () => this._handleHash());
        this._handleHash();
    },

    // ============ 认证 ============
    _bindAuth() {
        const modal = document.getElementById('auth-modal');
        const form = document.getElementById('auth-form');
        const errBox = document.getElementById('auth-error');
        const submitText = document.getElementById('auth-submit-text');
        let mode = 'login';

        const setMode = (m) => {
            mode = m;
            document.querySelectorAll('.auth-tab').forEach(t =>
                t.classList.toggle('active', t.dataset.authTab === m));
            form.classList.toggle('register-mode', m === 'register');
            submitText.textContent = m === 'login' ? '登录' : '注册';
            errBox.textContent = '';
        };

        document.querySelectorAll('[data-auth-tab]').forEach(t => {
            t.addEventListener('click', () => setMode(t.dataset.authTab));
        });

        modal.addEventListener('click', (e) => {
            if (e.target === modal || e.target.matches('[data-close-modal]')) {
                this._closeAuthModal();
            }
        });

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const fd = new FormData(form);
            const u = fd.get('username').trim();
            const p = fd.get('password');
            const d = fd.get('display_name')?.trim();
            errBox.textContent = '';
            try {
                if (mode === 'login') await Auth.login(u, p);
                else await Auth.register(u, p, d);
                this._closeAuthModal();
                this.toast(mode === 'login' ? '欢迎回来' : '注册成功 ✦');
                form.reset();
            } catch (err) {
                errBox.textContent = err.message;
            }
        });

        this._openAuthModal = (m = 'login') => {
            setMode(m);
            modal.classList.add('show');
            setTimeout(() => form.querySelector('[name=username]').focus(), 100);
        };
        this._closeAuthModal = () => modal.classList.remove('show');
    },

    _renderAuthNav(user) {
        const el = document.getElementById('nav-auth');
        if (!el) return;
        if (user) {
            el.innerHTML = `
                <div class="auth-user" title="${user.display_name || user.username}">
                    <div class="philo-avatar" style="background:${user.avatar_color || '#4a5d8a'}">${user.avatar_emoji || '?'}</div>
                    <span>${user.display_name || user.username}</span>
                    <div class="auth-dropdown">
                        <button data-auth-action="me">个人中心</button>
                        <button data-auth-action="logout">登出</button>
                    </div>
                </div>
            `;
            el.querySelector('[data-auth-action="logout"]').addEventListener('click', async () => {
                await Auth.logout();
                this.toast('已登出');
            });
            el.querySelector('[data-auth-action="me"]').addEventListener('click', () => this.navigate('me'));
        } else {
            el.innerHTML = `<button class="auth-login-btn">登录 / 注册</button>`;
            el.querySelector('.auth-login-btn').addEventListener('click', () => {
                this._openAuthModal('login');
            });
        }
    },

    // ============ 路由 ============
    _bindNav() {
        document.querySelectorAll('[data-nav]').forEach(el => {
            el.addEventListener('click', (e) => {
                e.preventDefault();
                this.navigate(el.dataset.nav);
            });
        });
        document.querySelectorAll('[data-nav-back]').forEach(el => {
            el.addEventListener('click', () => {
                if (history.length > 1) history.back();
                else this.navigate('home');
            });
        });
    },

    navigate(page) {
        document.querySelectorAll('.page').forEach(el => el.classList.remove('active'));
        document.querySelectorAll('.nav-link').forEach(el => el.classList.remove('active'));
        document.getElementById('page-' + page)?.classList.add('active');
        document.querySelector(`.nav-link[data-nav="${page}"]`)?.classList.add('active');

        // 清 hash（除了进入 debate 详情）
        if (page !== 'debate' && location.hash.startsWith('#debate/')) {
            location.hash = '';
        }

        if (page === 'philo-square') this._loadPhiloSquare();
        if (page === 'topic-square') this._loadTopicSquare();
        if (page === 'clone') {
            if (!Clone._initialized) { Clone.init(); Clone._initialized = true; }
            Clone._loadMine();
        }
        if (page === 'me') this._loadMe();
        if (page === 'home') { this._renderHomeLatest(); }

        window.scrollTo({ top: 0, behavior: 'smooth' });
    },

    async reloadPhilosophers() {
        try {
            const philos = await API.listPhilosophers();
            this.philosophers = philos;
            this.philoMap = Object.fromEntries(philos.map(p => [p.id, p]));
            this._renderPhilosopherGrid();
            this._renderHomePhilos();
        } catch (e) { console.warn(e); }
    },

    async _handleHash() {
        const m = location.hash.match(/^#debate\/(\d+)$/);
        if (m) {
            await this.openDebate(parseInt(m[1], 10));
            return;
        }
        const t = location.hash.match(/^#topic\/(\d+)$/);
        if (t) {
            await this._openTopic(parseInt(t[1], 10));
        }
    },

    // ============ 提问页 ============
    _renderPresetTopics() {
        const el = document.getElementById('preset-topics');
        el.innerHTML = '';
        this.presetTopics.forEach((t) => {
            const chip = document.createElement('button');
            chip.className = 'preset-chip';
            chip.textContent = t.title;
            chip.addEventListener('click', () => {
                document.getElementById('proposition-input').value = t.proposition;
            });
            el.appendChild(chip);
        });
    },

    _renderEraTabs() {
        const el = document.getElementById('era-tabs');
        const eras = [
            { key: 'all', label: '全部' },
            { key: '先秦', label: '先秦' },
            { key: '古希腊', label: '古希腊' },
            { key: '古罗马', label: '古罗马' },
            { key: '古印度', label: '古印度' },
            { key: '中世纪', label: '中世纪' },
            { key: '宋代', label: '宋明' },
            { key: '近代', label: '近代' },
            { key: '现代', label: '现代' },
            { key: '当代', label: '当代' },
        ];
        el.innerHTML = '';
        eras.forEach(e => {
            const btn = document.createElement('button');
            btn.className = 'era-tab' + (e.key === this.currentEra ? ' active' : '');
            btn.textContent = e.label;
            btn.addEventListener('click', () => {
                this.currentEra = e.key;
                document.querySelectorAll('.era-tab').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this._renderPhilosopherGrid();
            });
            el.appendChild(btn);
        });
    },

    _renderPhilosopherGrid() {
        const el = document.getElementById('philosopher-grid');
        el.innerHTML = '';
        const list = this.currentEra === 'all'
            ? this.philosophers
            : this.philosophers.filter(p =>
                p.era === this.currentEra ||
                (this.currentEra === '宋代' && (p.era === '宋代' || p.era === '明代'))
            );
        list.forEach(p => {
            const chip = document.createElement('div');
            chip.className = 'philo-chip' + (this.selectedIds.has(p.id) ? ' selected' : '');
            chip.innerHTML = `
                <div class="philo-avatar" style="background:${p.color}">${p.avatar_emoji || p.avatar_text || '?'}</div>
                <div class="philo-info">
                    <div class="philo-name">${p.name_zh}</div>
                    <div class="philo-school">${p.school || p.subcategory || p.category || ''}</div>
                </div>
                ${p.skill_version > 0 ? '<span class="skill-badge" title="女娲 Skill 已就位">✦</span>' : ''}
            `;
            chip.addEventListener('click', () => {
                if (this.selectedIds.has(p.id)) this.selectedIds.delete(p.id);
                else this.selectedIds.add(p.id);
                chip.classList.toggle('selected');
                this._updateParticipantCount();
            });
            el.appendChild(chip);
        });
        this._updateParticipantCount();
    },

    _defaultSelect() {
        const defaults = ['laozi', 'confucius', 'socrates', 'kant', 'nietzsche', 'sartre', 'foucault', 'han-byungchul'];
        this.philosophers.filter(p => defaults.includes(p.slug)).forEach(p => this.selectedIds.add(p.id));
        this._renderPhilosopherGrid();
    },

    _updateParticipantCount() {
        document.getElementById('participant-count').textContent = this.selectedIds.size;
    },

    _bindComposer() {
        document.querySelectorAll('.seg[data-mode]').forEach(btn => {
            btn.addEventListener('click', () => {
                btn.parentElement.querySelectorAll('.seg').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this.mode = btn.dataset.mode;
            });
        });
        document.querySelectorAll('.seg[data-style]').forEach(btn => {
            btn.addEventListener('click', () => {
                btn.parentElement.querySelectorAll('.seg').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this.debateStyle = btn.dataset.style;
            });
        });

        document.querySelectorAll('[data-quick]').forEach(btn => {
            btn.addEventListener('click', () => {
                const action = btn.dataset.quick;
                if (action === 'all') {
                    this.philosophers.forEach(p => this.selectedIds.add(p.id));
                } else if (action === 'none') {
                    this.selectedIds.clear();
                } else if (action === 'random8') {
                    this.selectedIds.clear();
                    const pool = [...this.philosophers];
                    for (let i = pool.length - 1; i > 0; i--) {
                        const j = Math.floor(Math.random() * (i + 1));
                        [pool[i], pool[j]] = [pool[j], pool[i]];
                    }
                    pool.slice(0, 8).forEach(p => this.selectedIds.add(p.id));
                }
                this._renderPhilosopherGrid();
            });
        });

        document.getElementById('start-debate-btn').addEventListener('click', () => this._startDebate());
    },

    async _startDebate() {
        const proposition = document.getElementById('proposition-input').value.trim();
        if (!proposition) { this.toast('请输入你的命题'); return; }
        if (this.selectedIds.size === 0) { this.toast('请至少选择一位哲学家'); return; }
        if (this.selectedIds.size > 15) { this.toast('一次最多邀请 15 位'); return; }

        const btn = document.getElementById('start-debate-btn');
        btn.disabled = true;
        btn.querySelector('span').textContent = '正在召集哲人...';

        try {
            const debate = await API.createDebate({
                title: proposition.slice(0, 40),
                proposition,
                mode: this.mode,
                debate_style: this.debateStyle,
                participant_ids: Array.from(this.selectedIds),
            });
            location.hash = `#debate/${debate.id}`;
            await this.openDebate(debate.id, true);
        } catch (e) {
            this.toast('创建失败：' + e.message);
        } finally {
            btn.disabled = false;
            btn.querySelector('span').textContent = '开始辩论';
        }
    },

    // ============ 辩论详情 ============
    async openDebate(id, autoRun = false) {
        try {
            const debate = await API.getDebate(id);
            this.currentDebate = debate;
            this._renderDebatePage(debate);
            this.navigate('debate');

            if (debate.mode === 'chat') {
                const ums = await API.listUserMessages(id);
                const participants = debate.participant_ids.map(pid => this.philoMap[pid]).filter(Boolean);
                ChatMode.renderExisting(debate, participants, ums);
                ChatMode.setStatus({ done: debate.status === 'done', paused: debate.status === 'paused' });
            } else {
                this._renderExistingMessages(debate);
                await ZhihuMode.loadComments(id);
            }

            if (debate.status === 'done' && debate.messages.length > 0) {
                return; // 仅展示
            }
            if (debate.status === 'failed') {
                this.toast('上次辩论未成功 · 可重新发起');
                return;
            }
            if (autoRun || debate.status === 'pending' || debate.status === 'running' || debate.status === 'paused') {
                this._runDebateStream(debate);
            }
        } catch (e) {
            this.toast('加载失败：' + e.message);
        }
    },

    _renderDebatePage(debate) {
        document.getElementById('debate-title').textContent = debate.title;
        document.getElementById('debate-proposition').textContent = debate.proposition;
        const modeTag = debate.mode === 'zhihu' ? '知乎模式' : '群聊模式';
        const styleTag = debate.debate_style === 'sibian' ? '思辨' : '温和';
        document.getElementById('debate-mode-tag').textContent = `${modeTag} · ${styleTag}`;
        document.getElementById('like-count').textContent = debate.like_count || 0;

        const bar = document.getElementById('participants-bar');
        bar.innerHTML = '';
        debate.participant_ids.forEach(id => {
            const p = this.philoMap[id];
            if (!p) return;
            const item = document.createElement('div');
            item.className = 'pb-item';
            item.innerHTML = `
                <div class="philo-avatar" style="background:${p.color}">${p.avatar_emoji || p.avatar_text || '?'}</div>
                <span>${p.name_zh}</span>
            `;
            bar.appendChild(item);
        });

        // 模式容器切换
        document.getElementById('zhihu-container').classList.toggle('active', debate.mode === 'zhihu');
        document.getElementById('chat-container').classList.toggle('active', debate.mode === 'chat');
        document.getElementById('chat-topic-banner').innerHTML = `<strong>命题</strong> · ${debate.proposition}`;

        // 群聊才显示暂停按钮
        const pauseBtn = document.getElementById('chat-pause-btn');
        pauseBtn.style.display = debate.mode === 'chat' ? 'inline-flex' : 'none';

        ZhihuMode.reset();
        ChatMode.reset();
    },

    _renderExistingMessages(debate) {
        const participants = debate.participant_ids.map(id => this.philoMap[id]).filter(Boolean);
        if (debate.mode === 'zhihu') {
            ZhihuMode.renderExisting(debate, participants);
        } else {
            ChatMode.renderExisting(debate, participants, []);
        }
    },

    _runDebateStream(debate) {
        if (this.currentSSE) this.currentSSE.close();
        const mode = debate.mode;

        const sse = API.runDebate(debate.id, {
            onStart: () => {
                if (mode === 'chat') ChatMode.clearTyping();
            },
            onMessageStart: ({ philosopher_id }) => {
                const p = this.philoMap[philosopher_id];
                if (!p) return;
                if (mode === 'zhihu') {
                    ZhihuMode.startAnswer(p);
                } else {
                    ChatMode.showTyping(p);
                    setTimeout(() => ChatMode.startMessage(p), 300);
                }
            },
            onDelta: ({ philosopher_id, delta }) => {
                if (mode === 'zhihu') {
                    ZhihuMode.appendDelta(philosopher_id, delta);
                } else {
                    if (!ChatMode.msgs[philosopher_id]) {
                        const p = this.philoMap[philosopher_id];
                        if (p) ChatMode.startMessage(p);
                    }
                    ChatMode.appendDelta(philosopher_id, delta);
                }
            },
            onMessageEnd: ({ philosopher_id, content }) => {
                if (mode === 'zhihu') ZhihuMode.endAnswer(philosopher_id, content);
                else ChatMode.endMessage(philosopher_id, content);
            },
            onUserMessage: (um) => {
                // 其它用户或回放的用户 @ 消息
                if (mode === 'chat') {
                    // 简单处理：重新拉取 um 列表里如果本地没有这条，显示
                    // 为简洁，我们仅在回放模式下这样做
                }
            },
            onPaused: (d) => {
                if (mode === 'chat') {
                    ChatMode.clearTyping();
                    ChatMode.setStatus({ paused: true });
                    this.toast('辩论已暂停');
                }
            },
            onDone: async (data) => {
                if (mode === 'chat') {
                    ChatMode.clearTyping();
                    ChatMode.setStatus({ done: true, paused: false });
                }
                this.toast('辩论完成 ✦');
                // 知乎模式结束后加载评论区
                if (mode === 'zhihu') {
                    await ZhihuMode.loadComments(debate.id);
                }
            },
            onServerError: (data) => {
                this.toast('服务端错误：' + (data.message || '未知'));
                if (mode === 'chat') ChatMode.clearTyping();
            },
            onError: () => {
                if (mode === 'chat') ChatMode.clearTyping();
                this.toast('连接中断');
            },
        });
        this.currentSSE = sse;
    },

    // 群聊里用户发了 @，确保后端 stream 在运行（如果已结束则不重启）
    _ensureChatStreamRunning() {
        if (!this.currentDebate) return;
        if (ChatMode.isDone) return;
        if (this.currentSSE && this.currentSSE.readyState !== 2) {
            // 1 = OPEN, 0 = CONNECTING —— 都在运行
            return;
        }
        this._runDebateStream(this.currentDebate);
    },

    _bindDebateActions() {
        document.getElementById('like-btn').addEventListener('click', async () => {
            if (!this.currentDebate) return;
            try {
                const r = await API.likeDebate(this.currentDebate.id);
                document.getElementById('like-count').textContent = r.like_count;
            } catch {}
        });
        document.getElementById('share-btn').addEventListener('click', () => {
            const url = `${location.origin}/#debate/${this.currentDebate?.id}`;
            navigator.clipboard?.writeText(url);
            this.toast('链接已复制');
        });
    },

    _bindChatControls() {
        const pauseBtn = document.getElementById('chat-pause-btn');
        pauseBtn.addEventListener('click', async () => {
            if (!this.currentDebate) return;
            if (ChatMode.isDone) return;
            try {
                if (ChatMode.isPaused) {
                    await API.resumeDebate(this.currentDebate.id);
                    ChatMode.setStatus({ paused: false });
                    this._runDebateStream(this.currentDebate);
                    this.toast('继续辩论');
                } else {
                    await API.pauseDebate(this.currentDebate.id);
                    ChatMode.setStatus({ paused: true });
                    // 关闭本地 SSE（后端可能已在中途停）
                    if (this.currentSSE) { this.currentSSE.close(); this.currentSSE = null; }
                    this.toast('已暂停（当前发言会说完）');
                }
            } catch (e) {
                this.toast(e.message);
            }
        });
    },

    // ============ 哲学广场 ============
    _bindSquareTabs() {
        this.squareSort = 'latest';
        this.squareMode = null;
        document.querySelectorAll('[data-sq-sort]').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('[data-sq-sort]').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this.squareSort = btn.dataset.sqSort;
                this._loadPhiloSquare();
            });
        });
        document.querySelectorAll('[data-sq-mode]').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('[data-sq-mode]').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this.squareMode = btn.dataset.sqMode === 'all' ? null : btn.dataset.sqMode;
                this._loadPhiloSquare();
            });
        });

        this.topicSort = 'latest';
        document.querySelectorAll('[data-tq-sort]').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('[data-tq-sort]').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this.topicSort = btn.dataset.tqSort;
                this._loadTopicSquare();
            });
        });
    },

    async _loadPhiloSquare() {
        const el = document.getElementById('philo-square-list');
        el.innerHTML = '<div class="loading-indicator">加载中…</div>';
        try {
            const opts = { sort: this.squareSort, limit: 50 };
            if (this.squareMode) opts.mode = this.squareMode;
            const list = await API.listDebates(opts);
            if (!list.length) {
                el.innerHTML = '<div class="empty">还没有人发起辩论，成为第一个提问者吧。</div>';
                return;
            }
            this._renderDebateList(list, el);
        } catch (e) {
            el.innerHTML = '<div class="empty">加载失败</div>';
        }
    },

    _renderDebateList(list, target) {
        target.innerHTML = '';
        list.forEach(d => {
            const card = document.createElement('div');
            card.className = 'square-card';
            const modeLabel = d.mode === 'zhihu' ? '知乎模式' : '群聊模式';
            const date = new Date(d.created_at).toLocaleString('zh-CN', {
                month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
            });
            const avatars = (d.participant_ids || []).slice(0, 6).map(pid => {
                const p = this.philoMap[pid];
                if (!p) return '';
                return `<span class="sc-avatar" style="background:${p.color}" title="${p.name_zh}">${p.avatar_emoji || p.avatar_text || '?'}</span>`;
            }).join('');
            card.innerHTML = `
                <div class="sc-mode">${modeLabel} · ${d.participant_ids?.length || 0} 位参与</div>
                <h3 class="sc-title">${d.title}</h3>
                <p class="sc-propos">${d.proposition}</p>
                <div class="sc-avatars">${avatars}</div>
                <div class="sc-footer">
                    <span>${date}</span>
                    <div class="sc-stats">
                        <span>👁 ${d.view_count || 0}</span>
                        <span>♥ ${d.like_count || 0}</span>
                    </div>
                </div>
            `;
            card.addEventListener('click', () => {
                location.hash = `#debate/${d.id}`;
                this.openDebate(d.id);
            });
            target.appendChild(card);
        });
    },

    // ============ 问题广场 ============
    _bindTopicComposer() {
        const btn = document.getElementById('topic-submit-btn');
        btn.addEventListener('click', async () => {
            if (!Auth.isLoggedIn()) {
                this.toast('请先登录再发布问题');
                this._openAuthModal('login');
                return;
            }
            const title = document.getElementById('topic-new-title').value.trim();
            const prop = document.getElementById('topic-new-prop').value.trim();
            const cat = document.getElementById('topic-new-cat').value.trim();
            if (!title || !prop) { this.toast('标题和表述都必填'); return; }
            try {
                await API.createTopic({ title, proposition: prop, category: cat || null });
                this.toast('问题已发布');
                document.getElementById('topic-new-title').value = '';
                document.getElementById('topic-new-prop').value = '';
                document.getElementById('topic-new-cat').value = '';
                this._loadTopicSquare();
            } catch (e) {
                this.toast(e.message);
            }
        });
    },

    async _loadTopicSquare() {
        const el = document.getElementById('topic-square-list');
        el.innerHTML = '<div class="loading-indicator">加载中…</div>';
        try {
            const list = await API.listTopics(this.topicSort);
            if (!list.length) {
                el.innerHTML = '<div class="empty">还没有任何问题，来发第一个吧。</div>';
                return;
            }
            el.innerHTML = '';
            list.forEach(t => {
                const card = document.createElement('div');
                card.className = 'square-card topic-card';
                const date = new Date(t.created_at).toLocaleString('zh-CN', {
                    month: 'short', day: 'numeric',
                });
                card.innerHTML = `
                    ${t.is_preset ? '<div class="sc-mode">✦ 精选命题</div>' : ''}
                    ${t.category ? `<div class="sc-mode">${t.category}</div>` : ''}
                    <h3 class="sc-title">${t.title}</h3>
                    <p class="sc-propos">${t.proposition}</p>
                    <div class="sc-footer">
                        <span>${date}</span>
                        <div class="sc-stats">
                            <span>💬 ${t.debate_count} 场辩论</span>
                            <span>★ ${t.follow_count}</span>
                        </div>
                    </div>
                `;
                card.addEventListener('click', () => {
                    location.hash = `#topic/${t.id}`;
                    this._openTopic(t.id);
                });
                el.appendChild(card);
            });
        } catch (e) {
            el.innerHTML = '<div class="empty">加载失败</div>';
        }
    },

    async _openTopic(id) {
        // 简化：点击 topic 直接跳到提问页并填入命题 + 展示该 topic 下的辩论
        try {
            const topic = await API.getTopic(id);
            const debates = await API.listTopicDebates(id);
            document.getElementById('proposition-input').value = topic.proposition;
            this.currentTopicId = id;
            this.navigate('ask');
            // 在 composer 上方提示
            this.toast(`命题已载入 · ${topic.title}（已有 ${debates.length} 场辩论）`);
        } catch (e) {
            this.toast(e.message);
        }
    },

    // ============ 个人中心 ============
    _bindMeTabs() {
        document.querySelectorAll('[data-me-tab]').forEach(btn => {
            btn.addEventListener('click', () => {
                document.querySelectorAll('[data-me-tab]').forEach(x => x.classList.remove('active'));
                btn.classList.add('active');
                this._renderMeList(btn.dataset.meTab);
            });
        });
    },

    async _loadMe() {
        const hero = document.getElementById('me-hero');
        const content = document.getElementById('me-content');
        if (!Auth.isLoggedIn()) {
            hero.innerHTML = `
                <div class="empty">
                    请先<a href="#" data-login-hint>登录</a>以查看个人中心
                </div>`;
            hero.querySelector('[data-login-hint]').addEventListener('click', (e) => {
                e.preventDefault();
                this._openAuthModal('login');
            });
            content.style.display = 'none';
            return;
        }
        try {
            const s = await API.meSummary();
            hero.innerHTML = `
                <div class="me-card">
                    <div class="philo-avatar me-avatar" style="background:${s.user.avatar_color}">${s.user.avatar_emoji}</div>
                    <div class="me-meta">
                        <div class="me-name">${s.user.display_name || s.user.username}</div>
                        <div class="me-sub">加入于 ${new Date(s.user.created_at).toLocaleDateString('zh-CN')}</div>
                    </div>
                    <div class="me-stats">
                        <div class="me-stat"><b>${s.stats.debates}</b><span>辩论</span></div>
                        <div class="me-stat"><b>${s.stats.topics}</b><span>问题</span></div>
                        <div class="me-stat"><b>${s.stats.clones}</b><span>克隆</span></div>
                        <div class="me-stat"><b>${s.stats.comments}</b><span>评论</span></div>
                    </div>
                </div>
            `;
            content.style.display = 'block';
            this._renderMeList('debates');
        } catch (e) {
            hero.innerHTML = `<div class="empty">加载失败：${e.message}</div>`;
        }
    },

    _refreshMeIfActive() {
        if (document.getElementById('page-me').classList.contains('active')) {
            this._loadMe();
        }
    },

    async _renderMeList(tab) {
        const el = document.getElementById('me-list');
        el.innerHTML = '<div class="loading-indicator">加载中…</div>';
        try {
            if (tab === 'debates') {
                const list = await API.meDebates();
                if (!list.length) { el.innerHTML = '<div class="empty">还没发起过辩论</div>'; return; }
                this._renderDebateList(list, el);
            } else if (tab === 'topics') {
                const list = await API.meTopics();
                if (!list.length) { el.innerHTML = '<div class="empty">还没发布过问题</div>'; return; }
                el.innerHTML = '';
                list.forEach(t => {
                    const card = document.createElement('div');
                    card.className = 'square-card topic-card';
                    card.innerHTML = `
                        ${t.category ? `<div class="sc-mode">${t.category}</div>` : ''}
                        <h3 class="sc-title">${t.title}</h3>
                        <p class="sc-propos">${t.proposition}</p>
                        <div class="sc-footer">
                            <span>${new Date(t.created_at).toLocaleDateString('zh-CN')}</span>
                            <div class="sc-stats"><span>💬 ${t.debate_count}</span></div>
                        </div>
                    `;
                    card.addEventListener('click', () => {
                        location.hash = `#topic/${t.id}`;
                        this._openTopic(t.id);
                    });
                    el.appendChild(card);
                });
            } else if (tab === 'clones') {
                const list = await API.myClones();
                if (!list.length) { el.innerHTML = '<div class="empty">还没克隆过人物</div>'; return; }
                el.innerHTML = '';
                list.forEach(j => {
                    const card = document.createElement('div');
                    card.className = 'square-card';
                    card.innerHTML = `
                        <div class="sc-mode">${j.category || ''} · ${j.status}</div>
                        <h3 class="sc-title">${j.target_name}</h3>
                        <p class="sc-propos">${j.subcategory || ''} · ${j.target_name_en || ''}</p>
                        <div class="sc-footer">
                            <span>${new Date(j.created_at).toLocaleDateString('zh-CN')}</span>
                            <div class="sc-stats"><span>${j.progress_pct}%</span></div>
                        </div>
                    `;
                    card.addEventListener('click', () => {
                        this.navigate('clone');
                        setTimeout(() => Clone._openProgress(j), 100);
                    });
                    el.appendChild(card);
                });
            } else if (tab === 'comments') {
                const list = await API.meComments();
                if (!list.length) { el.innerHTML = '<div class="empty">还没写过评论</div>'; return; }
                el.innerHTML = '';
                list.forEach(c => {
                    const card = document.createElement('div');
                    card.className = 'comment-history-item';
                    card.innerHTML = `
                        <div class="chi-body">${c.content}</div>
                        <div class="chi-meta">
                            <span>${new Date(c.created_at).toLocaleString('zh-CN')}</span>
                            <a href="#debate/${c.debate_id}" class="chi-link">去辩论 →</a>
                        </div>
                    `;
                    el.appendChild(card);
                });
            }
        } catch (e) {
            el.innerHTML = `<div class="empty">加载失败：${e.message}</div>`;
        }
    },

    // ============ 首页卡片 ============
    _renderHomePresets() {
        const el = document.getElementById('home-presets');
        if (!el || !this.presetTopics.length) return;
        el.innerHTML = '';
        this.presetTopics.slice(0, 6).forEach(t => {
            const card = document.createElement('div');
            card.className = 'home-preset-card';
            card.innerHTML = `
                <h4>${t.title}</h4>
                <p>${t.proposition}</p>
            `;
            card.addEventListener('click', () => {
                document.getElementById('proposition-input').value = t.proposition;
                this.navigate('ask');
            });
            el.appendChild(card);
        });
    },

    _renderHomePhilos() {
        const el = document.getElementById('home-philos');
        if (!el || !this.philosophers.length) return;
        el.innerHTML = '';
        // 取前 12 位（有 skill 的优先）
        const sorted = [...this.philosophers].sort((a, b) => (b.skill_version || 0) - (a.skill_version || 0)).slice(0, 12);
        sorted.forEach(p => {
            const chip = document.createElement('div');
            chip.className = 'home-philo-chip';
            chip.innerHTML = `
                <div class="philo-avatar" style="background:${p.color}; width:44px; height:44px; font-size:20px;">${p.avatar_emoji || p.avatar_text || '?'}</div>
                <div class="hpc-name">${p.name_zh}</div>
                <div class="hpc-sub">${p.school || p.category || ''}</div>
            `;
            chip.addEventListener('click', () => {
                this.selectedIds.clear();
                this.selectedIds.add(p.id);
                this._renderPhilosopherGrid();
                this.navigate('ask');
            });
            el.appendChild(chip);
        });
    },

    async _renderHomeLatest() {
        const el = document.getElementById('home-latest-debates');
        if (!el) return;
        try {
            const list = await API.listDebates({ sort: 'latest', limit: 6 });
            if (!list.length) {
                el.innerHTML = '<div class="empty">还没有辩论，等待你发起第一场。</div>';
                return;
            }
            this._renderDebateList(list, el);
        } catch {}
    },

    // ============ 其它 ============
    _bindMobileNav() {
        const toggle = document.getElementById('nav-toggle');
        const nav = document.getElementById('site-nav');
        const backdrop = document.getElementById('nav-backdrop');
        if (!toggle || !nav) return;

        const close = () => {
            toggle.classList.remove('open');
            nav.classList.remove('open');
            backdrop.classList.remove('show');
        };
        toggle.addEventListener('click', () => {
            const opening = !toggle.classList.contains('open');
            toggle.classList.toggle('open');
            nav.classList.toggle('open');
            backdrop.classList.toggle('show', opening);
        });
        backdrop.addEventListener('click', close);
        // 点击导航链接后自动收起（移动端）
        nav.querySelectorAll('[data-nav]').forEach(el => {
            el.addEventListener('click', () => {
                if (window.innerWidth <= 768) close();
            });
        });

        // 群聊侧栏抽屉
        const chatToggle = document.getElementById('chat-members-toggle');
        const chatSidebar = document.querySelector('#chat-container .chat-sidebar');
        const chatBackdrop = document.getElementById('chat-sidebar-backdrop');
        if (chatToggle && chatSidebar) {
            const closeChatSide = () => {
                chatSidebar.classList.remove('open');
                if (chatBackdrop) chatBackdrop.classList.remove('show');
            };
            chatToggle.addEventListener('click', () => {
                const opening = !chatSidebar.classList.contains('open');
                chatSidebar.classList.toggle('open');
                if (chatBackdrop) chatBackdrop.classList.toggle('show', opening);
            });
            chatBackdrop?.addEventListener('click', closeChatSide);
        }
    },

    // ============ 页面可见性：返回时刷新（移动端 SSE 断线自愈） ============
    _bindVisibility() {
        document.addEventListener('visibilitychange', async () => {
            if (document.visibilityState !== 'visible') return;
            if (!this.currentDebate) return;

            // 如果辩论页正在展示、且未完成，尝试重新订阅
            const onDebate = document.getElementById('page-debate')?.classList.contains('active');
            if (!onDebate) return;

            try {
                const fresh = await API.getDebate(this.currentDebate.id);
                this.currentDebate = fresh;
                // 状态更新
                if (fresh.mode === 'chat') {
                    ChatMode.setStatus({
                        done: fresh.status === 'done',
                        paused: fresh.status === 'paused',
                    });
                }
                // 如果连接死了且辩论未结束，重连
                const sseDead = !this.currentSSE || this.currentSSE.readyState === 2;
                if (sseDead && fresh.status !== 'done' && fresh.status !== 'failed' && fresh.status !== 'paused') {
                    this._runDebateStream(fresh);
                }
            } catch {}
        });
    },

    _renderStarfield() {
        const el = document.getElementById('starfield');
        for (let i = 0; i < 40; i++) {
            const s = document.createElement('span');
            s.style.top = Math.random() * 100 + '%';
            s.style.left = Math.random() * 100 + '%';
            s.style.animationDelay = Math.random() * 3 + 's';
            s.style.animationDuration = (2 + Math.random() * 3) + 's';
            el.appendChild(s);
        }
    },

    toast(text) {
        const t = document.getElementById('toast');
        t.textContent = text;
        t.classList.add('show');
        clearTimeout(this._toastTimer);
        this._toastTimer = setTimeout(() => t.classList.remove('show'), 2800);
    },
};

document.addEventListener('DOMContentLoaded', () => App.init());
