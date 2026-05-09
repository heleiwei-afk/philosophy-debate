/**
 * 克隆人物页面逻辑
 */
const Clone = {
    categories: [],
    searchEnabled: false,
    selectedCategory: '哲学家',
    currentJobId: null,
    currentSSE: null,

    async init() {
        this._bindEvents();
        await this._loadCategories();
    },

    async _loadCategories() {
        try {
            const r = await fetch('/api/clone/categories', { credentials: 'include' });
            const d = await r.json();
            this.categories = d.categories || [];
            this.searchEnabled = !!d.search_enabled;
            this._renderCategories();
            this._renderSearchStatus();
        } catch (e) {
            console.warn('加载分类失败', e);
        }
    },

    _renderCategories() {
        const el = document.getElementById('clone-categories');
        if (!el) return;
        el.innerHTML = '';
        this.categories.forEach(c => {
            const chip = document.createElement('button');
            chip.className = 'category-chip' + (c.key === this.selectedCategory ? ' selected' : '');
            chip.innerHTML = `<span class="cat-emoji">${c.emoji}</span><span>${c.key}</span>`;
            chip.addEventListener('click', () => {
                this.selectedCategory = c.key;
                el.querySelectorAll('.category-chip').forEach(x => x.classList.remove('selected'));
                chip.classList.add('selected');
            });
            el.appendChild(chip);
        });
    },

    _renderSearchStatus() {
        const el = document.getElementById('clone-search-status');
        if (!el) return;
        if (this.searchEnabled) {
            el.innerHTML = '<span class="status-ok">✓ Tavily 搜索已启用，将用于补强模型不确定的细节</span>';
        } else {
            el.innerHTML = '<span class="status-warn">ⓘ 未配置搜索 API，将仅依赖模型自有知识（对主流人物影响很小）</span>';
        }
    },

    _bindEvents() {
        document.getElementById('clone-submit-btn')?.addEventListener('click', () => {
            this._startClone();
        });
    },

    async _startClone() {
        if (!Auth.isLoggedIn()) {
            App.toast('请先登录再使用克隆功能');
            App._openAuthModal('login');
            return;
        }
        const name = document.getElementById('clone-name').value.trim();
        const nameEn = document.getElementById('clone-name-en').value.trim();
        const subcat = document.getElementById('clone-subcat').value.trim();

        if (!name) { App.toast('请填写人物姓名'); return; }

        const btn = document.getElementById('clone-submit-btn');
        btn.disabled = true;
        btn.querySelector('span').textContent = '正在召唤女娲...';

        try {
            const r = await fetch('/api/clone', {
                method: 'POST',
                credentials: 'include',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    target_name: name,
                    target_name_en: nameEn || null,
                    category: this.selectedCategory,
                    subcategory: subcat || null,
                }),
            });
            if (!r.ok) {
                const err = await r.json().catch(() => ({}));
                throw new Error(err.detail || '创建任务失败');
            }
            const job = await r.json();
            this._openProgress(job);
            this._streamProgress(job.id);
            await this._loadMine();
        } catch (e) {
            App.toast(e.message);
        } finally {
            btn.disabled = false;
            btn.querySelector('span').textContent = '开始克隆';
        }
    },

    _openProgress(job) {
        const el = document.getElementById('clone-progress');
        el.classList.add('show');
        document.getElementById('cp-title').textContent = `${job.target_name} · ${job.category}`;
        document.getElementById('cp-status').textContent = '排队中';
        document.getElementById('cp-log').textContent = '';
        document.getElementById('cp-actions').innerHTML = '';
        this._renderPhases(0);
        this.currentJobId = job.id;
    },

    _renderPhases(currentPhase) {
        const phases = [
            { n: 0, name: '预校验', sub: '检查人物存在与素材充足度' },
            { n: 1, name: '六路采集', sub: '著作/访谈/社交/批评/决策/时间线' },
            { n: 2, name: '三重验证', sub: '跨域 / 生成力 / 排他性' },
            { n: 3, name: '构建 Skill', sub: '心智模型 + 启发式 + 表达 DNA' },
            { n: 4, name: '质量自检', sub: '3 个已知 + 1 个未知问题测试' },
        ];
        const el = document.getElementById('cp-phases');
        el.innerHTML = phases.map(p => {
            const cls = p.n < currentPhase ? 'done' :
                        p.n === currentPhase ? 'active' : '';
            const icon = p.n < currentPhase ? '✓' : p.n === currentPhase ? '⟳' : '○';
            return `
                <div class="cp-phase ${cls}">
                    <div class="cp-phase-icon">${icon}</div>
                    <div>
                        <div class="cp-phase-name">${p.name}</div>
                        <div class="cp-phase-sub">${p.sub}</div>
                    </div>
                </div>
            `;
        }).join('');
    },

    _appendLog(line) {
        const el = document.getElementById('cp-log');
        el.textContent += line + '\n';
        el.scrollTop = el.scrollHeight;
    },

    _streamProgress(jobId) {
        if (this.currentSSE) this.currentSSE.close();
        const es = new EventSource(`/api/clone/stream/${jobId}`);
        this.currentSSE = es;
        let gotDone = false;

        es.addEventListener('snapshot', (e) => {
            const d = JSON.parse(e.data);
            document.getElementById('cp-status').textContent = this._statusLabel(d.status);
            this._renderPhases(d.current_phase || 0);
            if (d.log_tail) {
                document.getElementById('cp-log').textContent = d.log_tail;
            }
        });
        es.addEventListener('phase_start', (e) => {
            const d = JSON.parse(e.data);
            document.getElementById('cp-status').textContent = `Phase ${d.phase} · ${d.title || ''}`;
            this._renderPhases(d.phase);
        });
        es.addEventListener('phase_done', (e) => {
            const d = JSON.parse(e.data);
            this._appendLog(`[Phase ${d.phase}] 完成 ${JSON.stringify(d.data_preview || {})}`);
        });
        es.addEventListener('log', (e) => {
            const d = JSON.parse(e.data);
            this._appendLog(d.message || '');
        });
        es.addEventListener('error', (e) => {
            if (e.data) {
                try {
                    const d = JSON.parse(e.data);
                    this._appendLog('[错误] ' + (d.message || ''));
                } catch {}
            }
        });
        es.addEventListener('done', async (e) => {
            gotDone = true;
            const d = JSON.parse(e.data);
            es.close();
            this.currentSSE = null;
            await this._onJobDone(jobId, d);
        });
        es.onerror = () => {
            if (!gotDone) {
                document.getElementById('cp-status').textContent = '连接中断';
            }
            es.close();
        };
    },

    _statusLabel(s) {
        return {
            pending: '排队中',
            running: '进行中',
            done: '已完成',
            failed: '失败',
            paused: '已暂停',
        }[s] || s;
    },

    async _onJobDone(jobId, data) {
        // 拉任务最新状态
        const r = await fetch(`/api/clone/${jobId}`, { credentials: 'include' });
        const job = await r.json();
        document.getElementById('cp-status').textContent = this._statusLabel(job.status);
        this._renderPhases(job.current_phase || 0);

        const actions = document.getElementById('cp-actions');
        actions.innerHTML = '';
        if (job.status === 'done' && job.result_philosopher_id) {
            const debateBtn = document.createElement('button');
            debateBtn.className = 'primary-btn';
            debateBtn.style.maxWidth = '280px';
            debateBtn.textContent = '邀请他进辩论';
            debateBtn.addEventListener('click', async () => {
                // 刷新 App 的哲学家列表，跳到首页并默认勾选
                await App.reloadPhilosophers();
                App.selectedIds.clear();
                App.selectedIds.add(job.result_philosopher_id);
                App._renderPhilosopherGrid();
                App.navigate('home');
            });
            actions.appendChild(debateBtn);
        }
        if (job.status === 'failed') {
            const retryBtn = document.createElement('button');
            retryBtn.className = 'mini-btn';
            retryBtn.textContent = '重试';
            retryBtn.addEventListener('click', () => this._startClone());
            actions.appendChild(retryBtn);
        }
        await this._loadMine();
    },

    async _loadMine() {
        if (!Auth.isLoggedIn()) {
            document.getElementById('clone-mine-block').style.display = 'none';
            return;
        }
        try {
            const r = await fetch('/api/clone/mine', { credentials: 'include' });
            if (!r.ok) return;
            const list = await r.json();
            const block = document.getElementById('clone-mine-block');
            const target = document.getElementById('clone-mine-list');
            if (!list.length) {
                block.style.display = 'none';
                return;
            }
            block.style.display = 'block';
            target.innerHTML = '';
            list.forEach(j => {
                const el = document.createElement('div');
                el.className = 'mine-item status-' + j.status;
                el.innerHTML = `
                    <div class="mi-main">
                        <span class="mi-name">${j.target_name}</span>
                        <span class="mi-cat">${j.category || ''}</span>
                    </div>
                    <div class="mi-meta">
                        <span class="mi-status">${this._statusLabel(j.status)}</span>
                        ${j.status === 'running' ? `<span class="mi-pct">${j.progress_pct}%</span>` : ''}
                    </div>
                `;
                el.addEventListener('click', () => {
                    this._openProgress(j);
                    this._streamProgress(j.id);
                });
                target.appendChild(el);
            });
        } catch (e) {
            console.warn(e);
        }
    },
};
