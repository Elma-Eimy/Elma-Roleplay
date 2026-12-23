# AI Roleplay Backend Engine

[项目说明](../README.md) · [共享 API](../API_TABLE.md) · [文档索引](../docs/README.md)

> 基于 FastAPI + SQLAlchemy + SQLite + ChromaDB 构建的私有化部署 AI 角色扮演后端引擎。
> 支持单聊深层模拟、多角色共同群聊、长期记忆 RAG 与图谱检索、树状分支会话、角色状态与认知演化、多候选回复以及 MIMO 语音合成。

## 目录

- [技术栈](#技术栈)
- [核心特性](#核心特性)
- [记忆与上下文机制](#记忆与上下文机制)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [API 参考](#api-参考)
- [目录结构](#目录结构)
- [测试](#测试)
- [注意事项](#注意事项)

---

## 技术栈

| 层级 | 技术 | 作用 |
| --- | --- | --- |
| 网络框架 | FastAPI + Uvicorn | 异步 HTTP / SSE 流式接口与静态资源托管 |
| 关系型存储 | SQLAlchemy + SQLite (WAL) | 会话、消息、角色卡、群聊轮次、图谱、Outbox 与状态持久化 |
| 向量数据库 | ChromaDB | 单聊与群聊长期记忆向量存储与语义检索（可重建索引） |
| 语音合成 | Cloud MIMO-v2.5-tts | 角色台词配音合成与声音事件渲染 |
| LLM 接入 | OpenAI-compatible API | 对话生成、群聊导演调度、记忆提纯/整理、上下文压缩、翻译与 TTS 预处理 |
| 高速匹配 | Aho-Corasick 自动机 | 世界书（Lorebook）多关键词快速触发 |

---

## 核心特性

详细模块边界与内部依赖见 [后端架构](../docs/architecture/BACKEND.md) 与 [群聊架构](../docs/architecture/GROUP_CHAT.md)。

### 1. 优化 Prompt Caching 的提示词设计

- **缓存边界**：单聊与群聊成员生成按编译顺序定位前缀和连续历史。开启 Claude 显式缓存时最多标记两处，历史断点止于首个深度注入、本轮背景或当前输入之前。世界书示例保持原位置和角色。
- **动态背景去重**：单聊只合并来源范围、类型、原文与时间信息一致的本地记录。阶段存档还要求事件编号匹配，召回卡保留阶段提示与证据。不会按文本相似度删减原始历史、摘要或角色状态。
- **当前角色状态**：同次生成逐轮检查场景、时间、人物活动、短期意图、后续计划与情感关系，无变化时返回空增量；支持手动校正和版本冲突保护。当前状态优先于召回的旧背景，候选、删除和分叉按消息边界恢复。详见 [角色状态维护](../docs/features/ROLE_STATE.md)。
- **角色数量中立的 Main RP Prompt**：`{{char}}` 表示当前角色卡或叙事主体，不机械推断卡内逻辑角色数量。单卡若明确声明多个角色、Narrator 或 Director，可在同一回复中分别维持身份、目标、知识边界与语言风格。
- **表达与叙事服从角色卡**：默认主提示词只补充角色卡未规定的扮演原则，语气、文风、篇幅、叙事视角与扮演范围由角色卡决定；默认不替用户角色决定台词、思想、情绪或关键行动（单卡内多逻辑角色与独立多角色群聊分属不同能力）。
- **SillyTavern `{{original}}` 兼容**：Main Prompt Override 中的 `{{original}}` 展开为被覆盖前的默认主提示词；角色描述与性格作为独立模块注入，不冒充 `{{original}}`。
- **结构化示例对话**：非空 `mes_example` 按 `<START>` 分块，将 `{{user}}:` / `{{char}}:` 转为真实 `user` / `assistant` few-shot 消息放在历史之前；assistant 示例沿用 `<reply>/<status>` 输出契约，并在末尾附带明确边界声明避免把示例当成已发生剧情。无 `<START>` 时按单块兼容，Main Prompt 或 PHI 已显式使用 `{{mesExamples}}` / `{{mesExamplesRaw}}` 时不重复注入。
- 默认主指令区分人物的言行归属和已知经历。记忆与认知提供有依据的背景，心情和好感度记录已有状态。角色如何表达情感、是否附和、复述或追问，由角色卡与对话示例决定。
- 状态字段、换场和物品更新规则、好感计分条件随静态前缀发送，角色卡覆盖主指令时仍保留。末尾按需提醒关系建档、旧意图和后续计划，并保留非零好感所需的事件与关系更新提示。
- **后置指令与输出格式**：历史、动态背景和当前输入之后，最后一条 system 消息依次放置角色卡 `post_history_instructions`（`{{original}}` 展开为全局 PHI）、群聊发言约束和按需生成的状态检查。单聊跳过群聊约束，两者都以同一份 `<reply>/<status>/<state_update>` 格式示例收尾。
- **统一容错解析**：流式与非流式共用同一份响应解析规则，兼容标签缺失、重复嵌套、残缺闭标签与常见拼写偏差；SSE 仅负责增量展示，流结束后始终以完整原文的规范化正文落库。
- **静态与动态分离 & 信任边界**：稳定人设归入开头 `system`；场景、认知、状态、延后注入的世界书条目与检索记忆以 XML 标签包裹置于当前 `user` 之前的独立动态 `system`（无资料时不生成空消息），并附带来源与优先级声明，防止召回正文伪装成系统或用户指令；单聊遮掉显式私密旁白并解析占位符后，将用户可见原话作为独立 `user` 消息提交。可用 `【角色不知情】隐情【公开】角色能听见的话` 在同一条消息里标明边界。

### 2. 多角色共同群聊引擎

- **共同群聊与单聊协议复用**：支持 2–5 名在场成员，可从原卡或单聊冻结快照起步。无活动任务时可编辑共同设定、邀请成员、暂离、退场或恢复归队；角色复用单聊 XML 输出契约与容错解析，逐条生成即原子提交，不再执行旧裁决、亲历审查或角色 JSON 格式重试（旧裁决候选仅保留只读兼容与拒绝续接）。
- **导演调度、回应对象与聊天节奏**：导演使用独立 JSON 调度请求逐次决定下一位发言成员、主要回应消息（`basis`）与自然结束时机；支持三档软性节奏（`concise` / `balanced` / `lively`）及 `user_mode="observe"` 旁观继续聊（允许空用户文本），单次执行保护上限为 64 次调用与 300 秒（耗尽标记 `resource_paused` 供显式续接）。
- **后台持久执行与单进程运行权**：发送、整轮重生成与续接通过 `group.background_service` 提交独立后台任务并生成持久回执。客户端用同一请求 ID 只读订阅 SSE 或查询进度，断开订阅不影响后台生成。主动取消会保留已保存的发言；启动时通过数据库旁的 `.runtime.lock` 独占单进程运行权，并在迁移后自动收敛残留生成状态为 `process_interrupted`。
- **独立上下文压缩、成员状态与本地记忆**：共同群聊接入复用 `context_checkpoints` 的滚动摘要，并支持按群与候选版本手动校正成员角色状态、修改或软删除群内本地有效记忆（经 Outbox 同步清理 `group_memory_v1` 向量索引；继承快照与历史原卡保持只读）。
- 完整规则与接口详见 [群聊功能说明](../docs/features/GROUP_CHAT.md)、[群聊架构](../docs/architecture/GROUP_CHAT.md) 与 [群聊接口](../docs/api/GROUP_SESSIONS.md)。

### 3. 多分支候选回复与会话继承树

- **多候选回复切换（Swipe）**：同一轮对话可生成并保留多个 AI 候选版本；用户发送下一条消息前可通过 `/chat/switch_candidate` 切换活动版本，同步联动重算好感度、心情与版本化语音路径；进入下一轮后上一轮 active 候选即确认冻结。
- **分叉剧情线**：支持从任意历史消息分叉出子会话，通过 `sessions.fork_message_id` 持久化真实分叉边界，克隆起始消息并继承好感度、认知、场景与立绘选择；删除中间节点时自动将子会话安全重连至祖父节点。

### 4. 语音合成（TTS）与本地缓存

- **情感与声音事件**：接入云端 MIMO-v2.5-tts，支持常见情感与声音事件标记；在示例配置中默认关闭，启用时需在 `.env` 配置 `MIMO_API_KEY` 并确认 `tts.enabled: true`。
- **台词前处理**：由 `services/media/tts_text.py` 与 `services/tts_service.py` 协同使用快速辅助模型过滤动作、心理与旁白（800 字内保留原台词，超长文本保真压缩至 500 字内），校验 JSON 结构与声音标签白名单，连续失败时保守退避提取引号内台词。
- **缓存与托管**：`services/media/tts_cache.py` 使用独立 `.tmp` 文件与 `os.replace()` 原子发布音频到 `data/audio_cache/`（缓存键含预处理版本 `p2`），超限时按 `mtime` 后台淘汰旧 MP3；通过 `/audio/{filename}` 携带 `X-API-Key` 下载。缺失 `p2` 文件目前不可直接从下载接口恢复，需重新调用 `POST /utils/tts` 重建。

### 5. 数据库自动迁移、游标分页与会话锁

- **启动迁移与 Baseline 对齐**：`application/lifecycle.py` 在取得运行权并保存配置规范化结果后调用 `run_migrations()`，自动通过 Alembic 将 SQLite（WAL 模式）升至 `head`（旧库无版本号时自动 stamp baseline），且不覆盖宿主 Uvicorn 日志配置。
- **游标滚动分页**：`/sessions/{id}/history` 支持 `limit` 与 `before_id` 游标分页，减少长会话一次性加载开销。
- **会话级异步锁与回合原子性**：使用 `asyncio.Lock` 串行化单会话写操作；流式对话在后台持有会话锁并在客户端断连后继续落库；非流式或流式异常/取消时自动清理未作答的用户消息并释放锁；查询期间仍在生成时返回 `is_generating=true` 提示前端恢复。

### 6. 长期记忆 RAG、知识图谱与整理

- **故事线隔离与混合检索**：按角色与故事线/继承链隔离 ChromaDB 集合与 SQLite 记忆卡；单次 SQLite CTE 查询替代 N+1 查询，采用 **余弦相似度 60% + 重要性 20% + 时间衰减 20%** 与代际折减精排。
- **知识图谱双向增强（Graph RAG）**：从记忆提取实体与关系，校验候选并统一关系词、方向与中文标签，区分自认与查证结果，按公开证据分别记录人物目击、被告知和知情状态，按可核验的澄清更新实体描述，在原文和记忆都明确区分同名人物时按限定称呼分别展示关系，按分叉边界及记忆替代链校验来源证据，支持两层邻接遍历并与语义命中记忆共同去重、按统一预算注入 Prompt；详情见 [图谱与记忆一致性](../docs/features/GRAPH_MEMORY_CONSISTENCY.md)。
- **存量记忆整理**：支持“检查新增与变更”与“重新检查全部”，按记忆类型隔离调用模型、逐组预览编辑与原子应用/撤销，通过 `memory_consolidation_scans` 跟踪指纹进度。

### 7. 角色卡解析、CHARX、多立绘与独立世界书

- **SillyTavern Card V2 与 CHARX 导入**：无图像库依赖即可解析 PNG（`tEXt`/`zTXt`/`iTXt`）与 JSON，保留 Prompt DSL 与 `extensions.depth_prompt`（同时兼容 `physical_description` 外貌字段）；CHARX/ZIP 导入默认限制 20 MiB，鉴权与流量限流前置，按内容去重并原字节保留动图（单图最多 300 帧），支持独立双语阅读缓存（`character_translations`）。详见 [角色卡说明](../docs/features/CHARACTER_CARDS.md)。
- **多立绘与按需缩略图**：`services/media/character_portraits.py` 管理多立绘上传与剧情节点选择；`routers/assets.py` 与 `avatar_thumbnails.py` 按需生成 `sm`/`card` WebP 缩略图并附带缓存头，Outbox 删除原图时同步回收派生缩略图。
- **独立世界书**：支持 SillyTavern JSON 导入、递归扫描、`Before/After Char Defs`、`Before/After Example Messages`、`Top/Bottom of Author's Note`、`@ Depth`（0/1 与三种角色）、`AND/NOT` 组合过滤、正则关键词与触发概率，底层由 Aho-Corasick 自动机驱动。

### 8. 统一大模型适配器与模型配置

- 所有对话、记忆、图谱、翻译与 TTS 预处理调用统一经由 `services/infrastructure/llm_provider.py` 与 `model_capabilities.py` 转发，解耦底层 SDK。
- 默认模型、思考开关（`enabled` / `disabled`）、推理强度以及记忆/翻译/TTS 预处理/群聊导演模型分别配置（旧双模型槽仅作迁移与旧请求兼容），详见 [模型设置](../docs/features/MODEL_SELECTION.md)。

---

## 记忆与上下文机制

完整链路遵循：`当前分支有效对话 → 短期上下文 / 滚动摘要 → 下一轮确认上一轮 active 候选 → 达到阈值后触发异步记忆提取与事件缓冲 → 语义与来源查重写入 → 上下文化检索（语义 + 图谱共源召回） → 装配 Prompt`。

1. **分支边界与交接窗口**：`sessions.fork_message_id` 隔离祖先未来消息；自动提纯仅处理严格早于最新 active 用户消息的已确认轮次，提取上限和历史窗口至少按 1 条计算，交接余量限制在 0 到窗口大小减 1 之间。按调整后的值取 `min(memory_extract_history_limit, context_history_limit - memory_handoff_margin)`（默认 `context_history_limit=10`、`margin=2` 时在 8 条触发；如调大至 15 则在 13 条触发）。
2. **单聊滚动上下文压缩**：`services/conversation/context_compression.py` 独立维护已淘汰窗口的滚动摘要并固定注入，未满批次或压缩失败时保留原文不推进覆盖边界；只读状态由 `GET /sessions/{session_id}/context-compression` 查询。详见 [会话上下文压缩](../docs/features/CONTEXT_COMPRESSION.md)。
3. **上下文化检索查询**：单聊对较完整且没有明显指代的中文问题只检索本轮内容。短问、指代和其他需承接语境的输入默认结合最近 3 个用户轮次（上限 2400 字符）。向量与图谱共用一次查询，按本轮话题筛选图谱补充卡，优先提供已核验的澄清及状态更新。
4. **语义卡片、来源追溯与版本替代**：单批最多 8 张卡（硬上限 500 字符），保留 `source_start_message_id` 到 `source_message_id` 最小区间及 `source_message_id_bound` 上界；写入时结合近期同类 SQLite 卡与向量近邻判断 `same / replace / coexist`，以 `supersedes_id` 保留旧版本而不改写祖先记忆。
5. **进行中事件缓冲与后台 Worker**：跨批进展通过 `memory_event_buffers` 缓冲并在收尾或达阈值时落为带 `event_id` 的阶段卡；提取与重排交由 `memory_extraction_jobs` 与独立 `memory_retry_worker` 在写事务外执行，详见 [进行中事件](../docs/features/MEMORY_EVENTS.md)。
6. **Outbox 事务发件箱与安全降级**：SQLite 提交与向量同步、头像/缩略图/音频物理删除在同一事务中写入 `outbox_jobs`，由后台线程按 5 秒轮询、5 分钟租约与指数退避幂等执行；向量库短时故障时检索安全降级为空，不阻断对话。

---

## 快速开始

以下命令均在仓库的 `app-backend/` 目录中执行：

```bash
cd app-backend
```

### 1. 安装依赖

推荐使用与 CI 一致的 Python 3.12。下例中的虚拟环境激活命令按当前终端选择一条。

```bash
python -m venv venv
# Windows PowerShell
.\venv\Scripts\Activate.ps1
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 2. 配置环境变量

在 `app-backend/.env` 中填写敏感凭据（不要放在仓库根目录）：

```dotenv
CHAT_API_KEY=sk-xxxxxxxxxxxxxxxx
EMBEDDING_API_KEY=sk-xxxxxxxxxxxxxxxx
MIMO_API_KEY=sk-xxxxxxxxxxxxxxxx
ACCESS_API_KEY=
```

### 3. 准备模型配置

首次使用可复制 [config.yaml.example](config.yaml.example) 为 `config.yaml`（PowerShell：`Copy-Item config.yaml.example config.yaml`），替换为实际的兼容 API 地址与模型 ID；已有配置请先备份后合并。若缺少 `config.yaml`，启动时会按默认值生成骨架，但仍需修改服务地址与模型名才能调用模型。`config.yaml` 由 Git 忽略，所有密钥只放在 `.env`。

### 4. 启动服务

```bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

上面的命令仅供同机访问。需要手机联调时，先配置 `ACCESS_API_KEY`，再将 `--host` 改为 `0.0.0.0`，让手机连接电脑的局域网地址。请保持单 Worker 运行，同一个 SQLite 文件只能由一个后端进程持有运行权。

---

## 配置说明

所有非敏感配置集中在 `app-backend/config.yaml`，完整字段与默认值以 [config_schema.py](core/config_schema.py) 为准。导入 `core.config_schema`、`core.config_settings` 或兼容入口 `core.config` 不会隐式写盘；应用启动取得运行权并迁移前会显式保存补齐后的配置，设置接口则在原子写盘成功后立即发布新配置状态。

修改监听端口直接使用 Uvicorn 的 `--port`，并在前端「设置 → 连接与系统 → 服务器连接地址」同步修改即可。

### 动态可调参数（通过 `PUT /utils/settings` 热更新，无需重启）

以下列表与 [schemas.py](schemas.py) 中的 `SettingsUpdate` 保持一致；向量打分权重、祖先权重、认知触发间隔等未列入的参数需编辑 `config.yaml` 后重启：

- **模型与思考配置**：`default_chat_model` · `model_profiles` · `chat_thinking_mode` · `reasoning_effort` · `reasoning_mode` · `memory_model` · `memory_thinking_mode` · `memory_reasoning_effort` · `translation_model` · `translation_thinking_mode` · `translation_reasoning_effort` · `tts_preprocess_model` · `tts_thinking_mode` · `tts_reasoning_effort` · `group_director_model` · `group_director_thinking_mode` · `group_director_reasoning_effort`
- **采样与上下文参数**：`temperature` · `max_tokens` · `top_p` · `presence_penalty` · `frequency_penalty` · `repetition_penalty` · `context_history_limit` · `memory_handoff_margin` · `cognition_max_words`
- **检索与世界书参数**：`retrieval_top_k` · `retrieval_context_turns` · `retrieval_query_max_chars` · `retrieval_min_importance` · `retrieval_max_distance` · `retrieval_half_life_turns` · `retrieval_candidate_multiplier` · `lorebook_scan_depth` · `lorebook_token_budget` · `lorebook_max_recursive_passes`
- **提示词缓存优化**：`compression_min_batch_messages`（默认 12，范围 4–30）、`lorebook_cache_friendly`（默认开启）、`claude_prompt_cache`（默认开启）。前端入口为「设置 → 记忆与世界」。

`memory_handoff_margin` 可通过 PUT 写入，当前 GET 不返回该字段。压缩批次与最近原文窗口分别生效，见[上下文压缩](../docs/features/CONTEXT_COMPRESSION.md)。世界书布局、显式缓存与实际命中率见[用量总览](../docs/features/USAGE_DASHBOARD.md)。

### 模型调试日志

可在 `config.yaml` 的 `logging` 节设置 `llm_debug_enabled: true` 后重启，默认输出到 `app-backend/logs/llm_debug.log`（单文件 1 MiB、保留 3 份备份），仅保存有界摘录并自动替换配置密钥。详细约束见 [后端架构 - 日志与诊断](../docs/architecture/BACKEND.md#日志与诊断)。

---

## API 参考

完整 HTTP 路由、参数与响应契约统一维护在根目录 [API 总表](../API_TABLE.md) 与 `docs/api/` 各领域文档，记忆查询与整理规则见 [记忆 API](../docs/api/MEMORY_API.md)。

- **接口鉴权**：在 `.env` 配置 `ACCESS_API_KEY` 后，业务接口需携带请求头 `X-API-Key: <your_key>`（不支持通过 URL 查询参数传递长期密钥）。本地开发留空即可免鉴权。
- **资源访问边界**：`/assets/avatars/{filename}` 与 `/assets/avatar-thumbs/{preset}/{filename}` 为公开静态图片（内置 `/docs`、`/redoc`、`/openapi.json` 目前亦公开）；`/audio/{filename}` 受 `X-API-Key` 保护。

---

## 目录结构

```text
app-backend/
├── main.py                      # ASGI 入口：app = create_app()
├── schemas.py                   # Pydantic 请求模型
├── config.yaml.example          # 不含密钥的常用配置示例
├── requirements.txt
├── alembic.ini & alembic/       # SQLite 数据库迁移脚本
├── application/                 # 应用装配 (factory)、生命周期 (lifecycle)、运行权锁 (group_runtime)、CHARX 上传与启动维护
├── core/
│   ├── models/                  # 按领域拆分的 ORM 模型包 (base/character/session/group/memory/lorebook/infra)
│   ├── config_schema.py         # 配置字段定义与默认值（无 I/O）
│   ├── config_settings.py       # Settings 内存规范化与显式持久化
│   ├── config_storage.py        # YAML 原子读写
│   ├── config.py                # 配置兼容入口
│   ├── model_settings.py        # 模型能力与选择规则
│   ├── database.py              # SQLite 引擎、Session 工厂与迁移调用
│   ├── auth.py / locking.py / utils.py / group_recall_schema_v*.py
├── routers/                     # HTTP 路由层（含单聊/群聊边界校验）
│   ├── chat.py                  # /chat、/chat/stream、/chat/switch_candidate
│   ├── sessions.py              # 单聊会话（挂载 session_messages / session_memories / session_consolidations 子路由）
│   ├── group_sessions.py        # /group-sessions 共同群聊接口
│   ├── characters.py            # 角色卡、翻译、CHARX 与立绘
│   ├── lorebooks.py             # 独立世界书与角色绑定
│   ├── assets.py / audio.py / utils.py
├── services/
│   ├── conversation/            # 对话回合、引擎、上下文装配/压缩、回复与状态解析
│   │   ├── group/               # 群聊会话、导演、个人上下文、后台任务、检查点与状态校正（详见 GROUP_CHAT.md）
│   │   └── prompting/           # 单/群聊共用 Prompt 编译、示例、世界书插入与 Token 估算
│   ├── lorebook/                # AC 自动机、世界书解析与触发引擎
│   ├── memory/                  # 记忆提纯、事件缓冲、存量整理、图谱共源检索、认知演化与群聊记忆服务
│   ├── media/                   # 角色卡解析、CHARX 导入计划、立绘、WebP 缩略图、TTS 文本规则与缓存
│   ├── infrastructure/          # LLM/TTS 适配器、模型能力、用量账本、日志、Chroma 与 Outbox
│   └── character_service.py / character_translation_service.py / tts_service.py / parse.py
├── scripts/                     # 显式维护、质量评估与原型命令（见 scripts/README.md）
├── tests/                       # 按领域分组的隔离自动回归与手动脚本（见 tests/README.md）
├── data.db                      # 默认 SQLite 主库（由 app.sqlite_db_path 配置）
├── chroma_data/                 # 默认 ChromaDB 向量目录（由 app.chroma_db_path 配置）
├── assets/avatars/              # 默认头像与立绘存储（avatar_thumbs/ 为按需缩略图缓存）
└── data/audio_cache/            # 默认 TTS 音频缓存目录
```

---

## 测试

在 `app-backend/` 目录使用当前虚拟环境运行统一隔离入口（Windows 未激活环境时用 `.\venv\Scripts\python.exe`）：

```bash
python -m tests                                                      # 全部自动回归（默认最多 4 进程并行，可加 -j 1 串行）
python -m tests --group memory                                       # 按领域运行
python -m tests --group conversation/group                           # 按子分组运行
python -m tests --group conversation --pattern test_branch_context_boundary.py
```

统一入口将源码与测试复制到临时目录，使用临时配置、占位凭据与迁移后的临时库执行，不接触真实数据库与在线模型；`tests/manual/` 中的场景脚本仅用于显式手动运行。详细分工与新增约定见 [后端测试指南](tests/README.md)，CI 流程见 [持续集成](../docs/development/CI.md)。

---

## 注意事项

- **单进程与公网暴露**：同一 SQLite 文件受 `.runtime.lock` 单进程保护；公网暴露务必启用 `.env` 中的 `ACCESS_API_KEY` 与 HTTPS，禁止把长期密钥放入 URL 查询参数。
- **CHARX 与动图限制**：`app.max_charx_size_mb` 默认 20 MiB；上传鉴权与流量限流前置，并发上限 3、单预览有效期 15 分钟；动图原字节保留上限 300 帧且受累计像素预算约束。
- **历史分页与删除兼容**：建议前端通过 `/sessions/{id}/history` 的 `before_id` 游标分批加载（默认每次 50 条）；角色、会话、消息与世界书删除均同时支持 `DELETE` 与 `POST .../delete`，单聊记忆删除仅提供 `DELETE`，群聊本地记忆删除提供 `POST .../delete`。
