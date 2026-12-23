# AI Roleplay System — 智能角色扮演系统

这是一个面向单用户私有化部署的 AI 角色扮演全栈应用。前端基于 Vue 3、uni-app、TypeScript 与 Pinia，支持 H5、App 与微信小程序；后端基于 FastAPI、SQLAlchemy、SQLite 与 ChromaDB，负责多分支对话、Prompt 编译、世界书、长期记忆、知识图谱与语音合成。

[API 总表](API_TABLE.md) · [更新日志](CHANGELOG.md) · [文档索引](docs/README.md) · [后端说明](app-backend/README.md) · [前端说明](app-frontend/README.md)

---

## 项目初衷与应用场景

本项目源于作者日常使用的私有化需求，希望在完全掌握本地数据的前提下，获得可控、可定制且具备长期记忆与世界观连续性的 AI 互动体验——既可用于小说创作辅助、角色对话练习，也适合日常个性化陪伴与多角色群像演绎。

同时，这套前后端一体化架构（FastAPI + uni-app 跨端）也希望能为正在搭建私有 AI 角色扮演系统的朋友提供参考。

---

## 核心产品功能

### 1. 故事首页、画册与叙事阅读体验
- **故事首页与角色画册**：首页将单聊与群聊故事按近期活动混排展示，支持继续上次剧情、查看角色横廊或从右上角 `+` 菜单发起单聊/群聊、导入角色卡；画册支持网格检索、作者快捷筛选与详细档案查看。
- **柔光叙事聊天**：支持流式打字输出、思考推理过程（`<reasoning_content>`）折叠与计时展示、情绪标签和好感度变化实时渲染，以及未发草稿的本机持久化。
- **多套阅读主题与排版**：内置浅色、深色与护眼「暖羊皮（`warm`）」三套主题，区分对话、描写与小说模式轮次分隔，适配系统“减少动画”偏好。
- **回忆册与角色专属配色**：长按已持久化消息可收藏原话快照到本机回忆册；可为每个角色挑选专属配色，联动改变聊天强调色与角色档案页细节。

### 2. 立绘背景、多立绘与角色卡工坊
- **清晰立绘聊天背景**：支持纯净背景与居中清晰角色立绘。立绘保留原色，消息以半透明气泡叠放；手机端居中铺满，宽屏端提供双栏或居中舞台布局并保留完整人物。
- **手动多立绘与按需缩略图**：可为角色上传多张无标签立绘（PNG/JPEG/WebP），在聊天侧栏随时切换，选择随剧情消息节点、候选切换与分支恢复；列表与封面优先加载服务端按需生成的 WebP 缩略图。
- **角色卡与 CHARX/ZIP 导入**：支持解析 SillyTavern PNG（`tEXt`/`zTXt`/`iTXt`）与 JSON 角色卡，以及默认 20 MiB 上限的 CHARX/ZIP 角色包预览导入（保留 GIF/APNG/动态 WebP 原字节，已有角色可单独补图、更新设定、同步内嵌世界书或更换默认开场）。套图分组、开场与图像自动关联及情绪自动切换仍为待办。
- **角色中文阅读副本**：可手动将角色设定翻译并独立缓存为中文阅读副本，切换浏览而不修改原始英文卡面或注入模型的 Prompt。

### 3. 多角色共同群聊
- **成员与起点快照**：支持 2–5 名角色在场，可从原卡或单聊快照起步。群聊中可编辑共同设定、邀请新角色、安排暂离或退场，已退场角色可带着原有记忆归队。
- **导演调度与单聊协议复用**：后端导演逐次决定下一位发言角色、主要回应对象与自然结束时机；角色直接复用单聊 XML 输出契约与状态解析，前端通过只读 SSE 展示正在生成的发言，逐条保存完整回复，流不可用时切回进度轮询。详见[群聊说明](docs/features/GROUP_CHAT.md)。
- **旁观继续聊、节奏档位与主动停止**：输入区上方提供「先不插话 · 继续聊」旁观入口与三档软性节奏（简短收口 / 自然节奏 / 爱接茬多聊），生成期间可随时主动停止并保留已完成发言前缀。
- **整轮候选、续接与宽屏同台**：支持整轮重生成、候选切换、资源暂停后的检查点续接与轮次撤回；宽屏详情页支持最多 3 名成员立绘同台并随发言自动聚焦，也可点击锁定视角。
- **群内状态与本地记忆**：支持按群与候选版本手动校正成员角色状态，支持编辑或软删除群内产生的本地有效记忆（继承快照与历史原卡保持只读；群聊暂不开放存量记忆整理）。

### 4. 多分支剧情与时间线
- **多候选回复切换**：最新未确认的单聊轮次可以重生成和切换候选。各版本共用本轮开始时的好感度和心情，切换时同步恢复对应状态与语音。
- **树状剧情分叉**：支持从任意历史消息节点分叉出新故事线，持久化 `fork_message_id` 边界并继承当时状态，可通过分支树（`BranchTreeView`）自由切换不同时间线。

### 5. 提示词编译、世界书与角色状态
- **提示词与缓存**：编译器分开组织稳定设定和本轮背景。单聊会过滤显式标记的私密旁白，将角色可见的用户输入独立发送，最后附上角色卡后置指令和回复、状态输出规则。
- **角色卡 DSL 与 Token 观测**：支持 `{{original}}`、`<START>` 分块示例与 `extensions.depth_prompt`；单聊和群聊成员均可预览当前组装结果，按区段查看来源和 Token 估算。
- **独立百科世界书**：兼容 SillyTavern JSON 格式、`Before/After Char Defs`、`@ Depth`、正则关键词、触发概率及四类组合过滤逻辑，使用 Aho-Corasick 自动机进行递归扫描与预算裁剪。
- **当前角色状态**：随对话增量记录场景及各人物的姿势、衣着与位置变化，支持侧栏手动校正与版本冲突保护，优先于召回的旧背景进入 Prompt。

### 6. 长期记忆、知识图谱与语音合成
- **滚动上下文压缩**：单聊与共同群聊均支持对超出最近窗口的已确认对话生成滚动摘要，保留未覆盖原文并遵守分支边界。
- **故事线隔离记忆与整理**：按故事线和继承链保存语义记忆，提纯仅处理已被下一轮确认的对话；支持进行中事件跨批缓冲、基于 `facets` 的分类筛选、以及可预览/可编辑/可撤销的存量记忆整理。
- **知识图谱联合召回（Graph RAG）**：从提纯记忆提取实体（含 `aliases` 别名）与关系，按来源指纹和分叉边界筛选并执行 2-hop 邻接遍历，与向量命中记忆合并去重后按统一预算注入。
- **记忆手记与关系图谱**：手记按日期排列。单聊中可从记忆卡核对来源对话，也可从关系图谱查看支持这段关系的记忆。
- **语音合成与缓存（TTS）**：集成小米 MIMO TTS，使用辅助模型提取或压缩实际台词并保护声音事件标签，本地缓存音频文件并在缺失绑定时支持按需重新合成。

### 7. 五分区设置与连接管理
- 设置分为「模型配置」「生成与采样」「记忆与世界」「外观与阅读」「连接与系统」。默认模型与辅助任务可分别配置，服务器地址和 `X-API-Key` 在「连接与系统」中填写。
- 底部「总览」可按时间、任务和模型查看 Token 用量、缓存命中率与近期调用。填入本机单价后可估算费用，详见[用量总览](docs/features/USAGE_DASHBOARD.md)。

---

## 核心技术与工程特性

- **模块化后端分层**：路由层按单聊子路由（`session_messages`、`session_memories`、`session_consolidations`）与群聊/资产域拆分；ORM 模型按领域组织于 `core/models/`；业务服务拆分为 `conversation`（含 `group/`、`prompting/`）、`lorebook`、`memory`、`media` 与 `infrastructure`。
- **单进程运行权与并发隔离**：后端通过 `.runtime.lock` 强制同一 SQLite 库单进程运行，启动时自动应用 Alembic 迁移并收敛异常中断的群聊任务；请求入口通过 `SessionAPIRouter` / `GroupSessionAPIRouter` 强制隔离单聊与群聊资源，单聊生成持有会话级 `asyncio.Lock`。
- **上下文化检索与混合精排**：RAG 与 Graph RAG 使用“当前问题 + 最近有效轮次”的有界上下文查询；检索采用余弦相似度、重要性与时间衰减三维加权，并叠加分支代际衰减。
- **事务型发件箱（Outbox）**：SQLite 是持久业务真源，ChromaDB 是可重建索引。向量同步、群聊记忆同步以及头像/缩略图/音频文件物理回收均通过 Outbox 任务表在事务提交后异步执行，支持租约自愈与指数退避重试。
- **回合原子性与凭据边界**：单聊发送或流式生成出错时自动清理未作答用户消息并释放会话锁；访问密钥仅通过 `X-API-Key` 请求头传递，不写入 URL 参数。

---

## 项目目录结构

```text
/APP
├── README.md                  # 项目概览与快速上手
├── API_TABLE.md               # 前后端共享 HTTP 路由索引
├── CHANGELOG.md               # 近期变更摘要与月度索引
├── AGENTS.md                  # 仓库协作规范与开发约束
├── docs/                      # 架构、功能、API、测试与规划文档
├── tools/                     # 文档链接检查脚本与自测
├── app-backend/               # 后端服务 (FastAPI + SQLAlchemy + ChromaDB)
│   ├── main.py                # ASGI 轻量入口
│   ├── schemas.py             # Pydantic 请求模型
│   ├── config.yaml.example    # 不含密钥的常用配置示例
│   ├── application/           # 应用工厂、生命周期、运行权锁与启动提示
│   ├── core/                  # 配置拆分模块、数据库迁移、鉴权、会话锁与 models/ 子包
│   ├── routers/               # chat、sessions（含消息/记忆/整理子路由）、group_sessions、characters、lorebooks、assets、audio、utils
│   ├── services/              # conversation/(group, prompting)、lorebook/、memory/、media/、infrastructure/
│   ├── alembic/               # 数据库迁移脚本
│   ├── scripts/               # 诊断、质量评估、原型回放与重置工具
│   ├── tests/                 # 隔离自动回归与手动场景
│   └── README.md              # 后端环境、配置、模块与测试说明
└── app-frontend/              # 前端多端应用 (Vue 3 + uni-app + TypeScript + Pinia)
    ├── src/
    │   ├── api/               # 领域接口封装、统一连接配置、App 传输与 mock/
    │   ├── types/             # 前后端交互共享类型
    │   ├── components/        # character/、chat/、dashboard/、common/
    │   ├── composables/       # 群聊轮次/立绘、CHARX 导入、记忆整理、角色状态、音频与滚动等组合逻辑
    │   ├── pages/             # index（首页）、character（画册/档案）、chat（单聊）、group（群聊）、dashboard（总览）、settings（设置与世界书）
    │   ├── store/             # Pinia 全局状态（会话、角色、聊天设置）
    │   ├── utils/             # SSE 协议、流缓冲、草稿、Markdown、展示辅助与主题工具
    │   ├── App.vue            # 全局语义变量与基础样式
    │   └── uni.scss           # 统一设计 Token
    ├── tests/                 # 离线自动回归
    └── README.md              # 前端环境、连接、多端开发与构建说明
```

---

## 全栈系统架构

```mermaid
graph TD
    subgraph Frontend ["app-frontend (Vue 3 / uni-app)"]
        UI["故事首页 / 画册档案 / 用量总览 / 设置"]
        CHAT_UI["单聊叙事 / 分支树 / 多立绘与暖羊皮主题"]
        GROUP_UI["共同群聊 / 旁观与节奏 / 宽屏多立绘同台"]
        AUDIO["TTS 音频播放与本地缓存"]
    end

    subgraph Backend ["app-backend (FastAPI Core Engine)"]
        API["FastAPI 路由与会话类型隔离"]
        LOCK["会话锁 & 单进程运行权"]

        subgraph Conv ["services/conversation"]
            ENGINE["单聊回合与流式引擎"]
            GROUP_ENG["群聊导演调度 & 轮次后台服务"]
            COMPILER["Prompt Compiler & 上下文滚动压缩"]
        end

        subgraph LoreMem ["services/lorebook & memory"]
            LORE["AC 自动机世界书引擎"]
            MEM["长期记忆 RAG / 事件缓冲 / 记忆整理"]
            GRAPH["Graph RAG 实体图谱与共源检索"]
        end

        MEDIA["services/media (立绘 / CHARX / WebP 缩略图 / TTS 预处理)"]
        INFRA["services/infrastructure (LLM 适配器 / 用量账本 / Outbox Worker)"]
    end

    subgraph Storage ["持久化存储"]
        DB[("SQLite WAL (会话 / 分支 / 群聊 / 图谱 / Outbox)")]
        VDB[("ChromaDB (单聊 & 群聊向量索引)")]
        FILES["受管头像立绘 / WebP 缩略图 / 音频缓存"]
    end

    LLM["OpenAI 兼容大模型 API"]
    MIMO["云端 MIMO TTS API"]

    UI -->|HTTP / X-API-Key| API
    CHAT_UI -->|SSE 流| API
    GROUP_UI -->|轮次任务 / 只读 SSE / 进度查询| API
    API --> LOCK
    API --> ENGINE
    API --> GROUP_ENG
    API --> MEDIA
    ENGINE --> COMPILER
    GROUP_ENG --> COMPILER
    COMPILER --> LORE
    COMPILER --> MEM
    MEM --> GRAPH
    ENGINE --> INFRA
    GROUP_ENG --> INFRA
    MEDIA --> INFRA
    ENGINE --> DB
    GROUP_ENG --> DB
    MEM --> DB
    INFRA -->|记录与汇总用量| DB
    INFRA -->|推理 / 提纯 / 压缩| LLM
    INFRA -->|幂等同步向量| VDB
    INFRA -->|清理无用媒体| FILES
    MEDIA -->|语音合成| MIMO
    MEDIA -->|读写资源| FILES
    FILES -->|受保护下载| AUDIO
    FILES -->|公开头像 / 缩略图| UI
```

---

## 快速部署与运行

### 1. 后端服务 (`app-backend`)

详细配置与机制说明请见 [后端说明](app-backend/README.md)，接口契约索引见 [API 总表](API_TABLE.md)。

1. **安装依赖**（推荐与 CI 一致的 Python 3.12）：
   ```powershell
   cd app-backend
   python -m venv venv
   # Windows PowerShell
   .\venv\Scripts\Activate.ps1
   # macOS / Linux 请改用 source venv/bin/activate
   python -m pip install -r requirements.txt
   ```
2. **创建 `.env` 密钥文件**（置于 `app-backend/.env`）：
   ```dotenv
   CHAT_API_KEY=sk-xxxxxxxxxxxxxxxx       # 对话大模型密钥
   EMBEDDING_API_KEY=sk-xxxxxxxxxxxxxxxx  # 向量模型密钥（可与对话相同）
   MIMO_API_KEY=sk-xxxxxxxxxxxxxxxx       # 小米 MIMO TTS 密钥（可选）
   ACCESS_API_KEY=                        # 外部访问保护密钥（本地联调可留空）
   ```
3. **准备 `config.yaml`**：
   首次使用可复制 [config.yaml.example](app-backend/config.yaml.example) 为 `app-backend/config.yaml`，填入聊天与向量模型的 API 地址和模型 ID。已有配置请先备份再合并。
4. **启动服务**（使用单 Worker，避免多进程竞争同一 SQLite 库）：
   ```bash
   uvicorn main:app --host 127.0.0.1 --port 8000 --reload
   ```

   同机调试使用回环地址。手机联调时改用 `--host 0.0.0.0`，配置 `ACCESS_API_KEY`，并在手机的「设置 → 连接与系统」中填写电脑的局域网地址和访问密钥。

### 2. 前端应用 (`app-frontend`)

支持编译为 H5、微信小程序与 Android/iOS App，详细连接与打包步骤见 [前端说明](app-frontend/README.md)。

1. **安装依赖**：
   ```bash
   cd app-frontend
   npm install
   ```
2. **本地 H5 开发预览**：
   ```bash
   npm run dev:h5
   ```
3. **生产构建**：
   ```bash
   npm run build:h5                       # H5 静态资源
   npm run build:mp-weixin                # 微信小程序
   npx --no-install uni build -p app-plus # App Plus
   ```

---

## 自动化测试与验证

- **后端隔离回归**：在 `app-backend/` 目录执行 `python -m tests`（Windows 未激活环境使用 `.\venv\Scripts\python.exe -m tests`）。脚本会将源码复制到临时工作区并构建临时库，不读写开发数据库或真实模型，默认开启多进程并行加速；按领域筛选与手动脚本见 [后端测试指南](app-backend/tests/README.md)。
- **前端离线回归与类型检查**：在 `app-frontend/` 目录执行 `npm test` 与 `npm run type-check`，覆盖流式协议、请求失效、群聊流程、模型配置与离线边界，详情见 [前端测试说明](app-frontend/tests/README.md)。
- **文档链接与 CI**：仓库根目录运行 `python tools/check_docs.py` 检查 Git 跟踪文档的本地链接与路径大小写；GitHub Actions 工作流（[ci.yml](.github/workflows/ci.yml)）在 PR 与推送 `main` 时并行校验文档链接、后端回归以及前端测试、类型检查和 H5 构建，说明见 [持续集成](docs/development/CI.md)。

---

## 数据备份与安全

- **单用户私有部署边界**：系统面向单人使用设计，数据库和向量集合未做多租户物理隔离。若暴露到公网，务必在 `app-backend/.env` 配置 `ACCESS_API_KEY`（并搭配 HTTPS / 反向代理）。头像与按需缩略图默认公开访问，音频下载与业务接口通过 `X-API-Key` 请求头鉴权。
- **默认数据目录（基于 `app-backend/`）**：
  - SQLite 关系数据库：`app-backend/data.db`（由 `app.sqlite_db_path` 配置）
  - ChromaDB 向量索引：`app-backend/chroma_data/`（由 `app.chroma_db_path` 配置）
  - 语音合成音频缓存：`app-backend/data/audio_cache/`（由 `tts.cache_dir` 配置）
  - 受管头像与立绘：`app-backend/assets/avatars/`（`assets/avatar_thumbs/` 为按需生成的缩略图缓存，可随时清理重建）
  - 迁移环境或整库备份时，请先停止后端进程，再一并备份上述数据库、向量目录、音频与头像目录（以及个人 `.env` 与 `config.yaml`）。

---

## 延伸文档

全部设计、业务规则与维护文档索引见 [文档导航](docs/README.md)，模块职责见 [后端架构](docs/architecture/BACKEND.md)、[前端架构](docs/architecture/FRONTEND.md) 与 [群聊架构](docs/architecture/GROUP_CHAT.md)，仓库协作约定见 [AGENTS.md](AGENTS.md)。
