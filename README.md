# 哲学辩论 · zxbl

> 邀请跨越 5000 年的思想者，让他们在你的命题下同场辩论。

从老子到尼采，从苏格拉底到福柯——提出你的问题，看 40 位哲学家如何回答、如何互相交锋。还能用 **女娲心智提取引擎** 克隆任何真实或虚构人物的思维方式，把他们也请进辩论场。

---

## ✨ 核心特性

### 哲学辩论
- **40 位精选哲学家**：先秦诸子、古希腊罗马、印度佛教、中世纪经院、宋明理学、近代理性、19 世纪德意志群星、当代批判理论
- **两种辩论模式**
  - **知乎模式**：每位独立长文（250-400 字），可以**评论追问，作者本人会自动回复**
  - **群聊模式**：实时对话，**可以暂停/继续，可以 @ 某人追问**
- **思辨 / 温和 两种风格**：思辨模式强制每人提出反驳、新区分或反问

### 女娲 · 心智克隆
- **5 层深度提取**：心智模型 / 决策启发式 / 表达 DNA / 时间线 / 价值观
- **三重验证**：跨域复现 / 生成力 / 排他性
- **4 阶段流式 pipeline**：六路采集 → 三重验证 → 构建 Skill → 质量自检
- **Tavily 搜索补强**（可选）：仅对 LLM 不确定的细节查询，节省额度
- **后台异步队列**：可暂停 / 恢复 / 重试失败任务

### 用户系统
- 用户名 + 密码 + JWT cookie 认证
- 个人中心：我的辩论 / 我的问题 / 我的克隆 / 我的评论
- 问题广场：用户发布命题，多场辩论可聚合到同一命题下

### 移动端友好
- 汉堡菜单 + 抽屉导航
- 群聊侧栏可展开为抽屉
- 100dvh / 44px 触控区 / 16px 字号防 iOS 缩放
- visibilitychange 自动 SSE 重连

---

## 🚀 快速开始

### 前置要求
- **Python 3.10+**（推荐 3.11）
- **MySQL 8+**（utf8mb4 字符集）
- **AI Key**：OpenAI 兼容服务（OpenAI / Claude / DeepSeek / 智谱 / 4sapi 等）
- **Tavily Key**（可选，免费 1000 次/月）

### 一键启动

```bash
./run.sh
```

首次运行会自动：
1. 创建虚拟环境
2. 安装依赖
3. 复制 `.env.example` 为 `.env`

接着编辑 `.env` 填入你的 Key，再次执行 `./run.sh`。浏览器打开 <http://localhost:8000>。

### 手动启动

```bash
# 1. 创建虚拟环境
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. 初始化 MySQL（确保 MySQL 已运行）
mysql -uroot < scripts/init_mysql.sql

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env 填入 Key

# 4. 启动
.venv/bin/uvicorn backend.main:app --reload --port 8000
```

---

## ⚙️ 配置说明（`.env`）

```env
# ============ AI 模型 ============
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=claude-opus-4-7      # 推荐：Claude Opus 4.7

# 女娲专用模型（可与辩论模型不同）
NUWA_MODEL=claude-opus-4-7

# ============ 搜索 API（女娲补强用，可选）============
SEARCH_PROVIDER=tavily
TAVILY_API_KEY=tvly-xxx           # 留空则降级为纯 LLM 知识

# ============ MySQL ============
DATABASE_URL=mysql+pymysql://root@127.0.0.1:3306/zxbl?charset=utf8mb4

# ============ 认证 ============
JWT_SECRET=随机生成的64位字符串
JWT_EXPIRE_HOURS=168
JWT_COOKIE_NAME=zxbl_token

# ============ 女娲任务队列 ============
NUWA_CONCURRENCY=1                # 同时跑几个克隆任务
NUWA_AUTO_REBUILD_ON_BOOT=false   # 启动时自动排队重造 40 位

# ============ 服务 ============
PORT=8000
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
```

### AI 提供商对照表

| 提供商 | BASE_URL | 推荐模型 |
|---|---|---|
| **Claude（推荐）** | `https://4sapi.com/v1`（中转）或 `https://api.anthropic.com/v1` | `claude-opus-4-7` |
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4o-mini` |
| **DeepSeek** | `https://api.deepseek.com/v1` | `deepseek-chat` |
| **Moonshot** | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| **智谱 GLM** | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |

**注意**：Claude opus 4.7 不支持 `temperature` 参数。本项目内置自动检测并跳过该参数，无需手动配置。

---

## 🧬 女娲克隆指南

### 克隆任意人物

1. 登录后访问 **顶栏 · 克隆人物**
2. 输入人物名（中/英文）
3. 选择分类（哲学家 / 科学家 / 企业家 / ...）
4. 点击"开始克隆"
5. 实时观察 5 阶段进度（约 3-12 分钟）

### 批量重造 40 位预置哲学家

预置的 40 位哲学家初始只有简单的 `style_tone`。运行女娲会为他们生成完整的 Skill JSON（心智模型、决策启发式、表达 DNA），辩论质量大幅提升。

**成本估算**：
- 每位约 30000 input + 18000 output tokens
- Claude Opus：~$0.30/人 → 40 人 ~$12
- DeepSeek：~$0.01/人 → 40 人 ~$0.5
- Tavily：每位约 0-3 次查询，全量 ≤ 120 次

**触发方式**（推荐手动控制）：

```bash
# 试跑 5 位（验证效果）
.venv/bin/python -m scripts.nuwa_rebuild --all --limit 5

# 全量
.venv/bin/python -m scripts.nuwa_rebuild --all

# 重造单个
.venv/bin/python -m scripts.nuwa_rebuild --slug laozi

# 查询进度
.venv/bin/python -m scripts.nuwa_rebuild --status

# 暂停 / 恢复 / 重试 failed
.venv/bin/python -m scripts.nuwa_rebuild --pause
.venv/bin/python -m scripts.nuwa_rebuild --resume
.venv/bin/python -m scripts.nuwa_rebuild --reset-failed
```

**最小侵入**：系统重造**只补 Skill 字段**（skill_json/skill_md/skill_version/skill_confidence），不会覆盖原 seed 的 avatar、color、school 等字段。

### 自动启动重造

编辑 `.env`：

```env
NUWA_AUTO_REBUILD_ON_BOOT=true
```

服务启动后会自动把所有 `skill_version=0` 的预置哲学家排队。

---

## 🔐 管理员操作

部分接口需要 `is_admin=True`：

```bash
# 设置某用户为管理员
mysql -uroot zxbl -e "UPDATE users SET is_admin=1 WHERE username='你的用户名';"
```

### Admin 接口

| 方法 + 路径 | 作用 |
|---|---|
| `POST /api/admin/rebuild-all` | 排队全部未克隆的预置哲学家（body: `{"limit": 5}` 可选） |
| `POST /api/admin/rebuild-one/{philo_id}` | 重造单个 |
| `GET  /api/admin/rebuild-status` | 队列状态 + 最近 20 个任务 |
| `POST /api/admin/rebuild-pause` | 把 pending 改为 paused |
| `POST /api/admin/rebuild-resume` | 把 paused 改回 pending |
| `POST /api/admin/rebuild-reset-failed` | 把 failed 重置为 pending 重试 |

---

## 📐 项目结构

```
zxbl/
├── .env.example                  # 配置模板
├── requirements.txt
├── run.sh                        # 一键启动
├── README.md
├── scripts/
│   ├── init_mysql.sql            # 建库
│   └── nuwa_rebuild.py           # 批量重造 CLI
├── backend/                      # FastAPI 后端
│   ├── main.py                   # 入口（lifespan + 路由 + 静态）
│   ├── config.py                 # .env 读取
│   ├── database.py               # MySQL + 轻量迁移
│   ├── models.py                 # 9 张数据表
│   ├── schemas.py                # Pydantic
│   ├── ai_client.py              # OpenAI 兼容（temperature 兜底）
│   ├── prompt_builder.py         # 优先用 skill_json，fallback 旧字段
│   ├── philosophers.py           # 40 位 seed
│   ├── topics.py                 # 10 个预设命题
│   ├── auth/
│   │   ├── security.py           # bcrypt + JWT
│   │   └── deps.py               # get_current_user 依赖
│   ├── nuwa/                     # 女娲心智提取引擎
│   │   ├── engine.py             # 主流程编排
│   │   ├── phases.py             # 4 阶段 pipeline
│   │   ├── search.py             # Tavily 适配
│   │   ├── schema.py             # Skill JSON 结构
│   │   ├── dna_renderer.py       # 表达 DNA → 行为指令
│   │   ├── worker.py             # 后台任务队列
│   │   └── prompts/              # 4 阶段 + system prompt 模板
│   └── routers/
│       ├── auth.py               # 注册/登录/登出/我
│       ├── philosophers.py
│       ├── debates.py            # 辩论 CRUD + @ 追问
│       ├── stream.py             # SSE 流（暂停/继续/@）
│       ├── clone.py              # 女娲克隆 API
│       ├── topics.py             # 问题广场
│       ├── comments.py           # 知乎评论 + AI 回复 SSE
│       ├── me.py                 # 个人中心
│       └── admin.py              # 管理员接口
└── frontend/                     # 原生 HTML/CSS/JS
    ├── index.html                # 5 大栏目 SPA
    ├── css/style.css             # 含完整移动端响应式
    └── js/
        ├── api.js                # API 客户端
        ├── auth.js               # 登录状态
        ├── app.js                # 主应用 / 路由
        ├── clone.js              # 克隆页
        ├── zhihu-mode.js         # 知乎模式 + 评论
        └── chat-mode.js          # 群聊模式 + @ + 暂停
```

---

## 🗄️ 数据库表

| 表 | 说明 |
|---|---|
| `users` | 用户（用户名/密码哈希/JWT/admin 标记） |
| `philosophers` | 哲学家（含女娲 skill_json 结构化数据） |
| `topics` | 命题（问题广场，可被多场辩论引用） |
| `debates` | 辩论（mode + debate_style + status） |
| `debate_participants` | 辩论参与者（替代 JSON 字段） |
| `messages` | 哲学家发言 |
| `user_messages` | 用户在群聊中的 @ 消息 |
| `comments` | 知乎评论（用户 + AI 回复） |
| `clone_jobs` | 女娲克隆任务队列 |

启动时自动 `CREATE TABLE IF NOT EXISTS`，新加列会自动 `ALTER TABLE`（仅针对 zxbl 库）。

---

## 📱 移动端访问

完全响应式，可直接用手机浏览器访问。

- **顶栏汉堡菜单**：≤768px 自动收起为抽屉
- **群聊侧栏抽屉**：移动端"群成员 (N)"按钮展开
- **iOS 不缩放**：所有输入框 16px 字号
- **可控触控**：所有按钮 ≥44px
- **后台返回不丢**：visibilitychange 重连 SSE

---

## 🔌 API 索引

| 模块 | 路径前缀 | 说明 |
|---|---|---|
| 认证 | `/api/auth` | register / login / logout / me |
| 哲学家 | `/api/philosophers` | list / preset-topics |
| 辩论 | `/api/debates` | CRUD / mention / pause / resume |
| 流式 | `/api/stream/debates/{id}/run` | SSE 辩论生成 |
| 克隆 | `/api/clone` | POST / mine / categories / SSE 进度 |
| 评论 | `/api/comments` | post / list / SSE 回复 |
| 话题 | `/api/topics` | CRUD / debates / follow |
| 个人中心 | `/api/me` | summary / debates / topics / comments |
| 管理员 | `/api/admin` | rebuild-all / status / pause / resume |

---

## 🐛 故障排查

### 模型报错 "temperature is deprecated"
本项目已内置兜底：检测到该错误后自动跳过 temperature 参数。

### SSE 中断
- 移动端切到后台再回来 → 自动重连
- 桌面端关闭浏览器再打开同一辩论 → 自动回放已生成内容
- 服务重启 → 进行中任务变 failed，可调 `/api/admin/rebuild-reset-failed`

### MySQL 字符集
确保库使用 `utf8mb4`：
```sql
SHOW CREATE DATABASE zxbl;  -- 应包含 utf8mb4
```

### 切换 AI 提供商
直接改 `.env` 的 `OPENAI_BASE_URL` 和 `OPENAI_MODEL`，重启服务。

---

## 🎭 已涵盖的 40 位哲学家

**东方古代**：老子、孔子、庄子、墨子、孟子、荀子、韩非子、释迦牟尼、龙树、商羯罗
**西方古代**：苏格拉底、柏拉图、亚里士多德、第欧根尼、伊壁鸠鲁、芝诺、塞涅卡、马可·奥勒留
**中世纪**：奥古斯丁、阿奎那、朱熹、王阳明
**近代西方**：笛卡尔、斯宾诺莎、霍布斯、洛克、休谟、康德、黑格尔、叔本华、尼采、马克思
**现当代**：维特根斯坦、海德格尔、萨特、加缪、福柯、罗尔斯、波普尔、韩炳哲

---

## 💡 10 个内置命题

1. 自由意志是否真实存在？
2. 死亡赋予生命意义，还是剥夺了意义？
3. 人性本善还是本恶？
4. 我们能认识客观真实吗？
5. 幸福是目的还是副产品？
6. 国家的合法性来自何处？
7. 科技进步是解放还是异化？
8. 道德是绝对的还是相对的？
9. "我"是一个真实的实体，还是幻觉？
10. 艺术的价值在于美还是真？

---

## 🙏 Credits

- 女娲心智提取方法论原作者：[花叔 Huashu / alchaincyf](https://github.com/alchaincyf/nuwa-skill)
- 哲学辩论体验设计与工程实现：本项目

## 📜 License

MIT
