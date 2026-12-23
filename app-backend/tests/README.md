# 后端测试

自动回归按职责分组，沿用标准库 `unittest`。使用当前后端虚拟环境，在 `app-backend/` 目录执行命令：

```bash
# 全部自动回归（测试模块不少于 4 个时默认最多 4 进程并行，可加 -j 1 切回单进程串行）
python -m tests

# 按领域或子分组运行
python -m tests --group memory
python -m tests --group conversation/prompting
python -m tests --group conversation/group

# 只运行单个测试模块
python -m tests --group conversation --pattern test_branch_context_boundary.py
```

Windows 未激活虚拟环境时，将命令中的 `python` 替换为 `.\venv\Scripts\python.exe`。

## 隔离机制与加速

- 统一入口 `python -m tests` 会将源码和自动测试复制到临时目录，生成测试配置、占位凭据与头像夹具，并迁移临时 SQLite 数据库，再运行测试；ChromaDB 和音频目录均位于临时目录，不读取或修改开发用的 `.env`、`config.yaml`、数据库或媒体文件。
- 并发分片在测试 SQLite 连接与群聊夹具上启用 `PRAGMA synchronous=OFF`、`PRAGMA temp_store=MEMORY` 及进程内模板基线库拷贝以缩短运行耗时（不影响生产代码）。子进程结束后自动清理临时目录，发现失败或没有匹配测试时返回非零退出码。
- GitHub Actions 在 Python 3.12 / Ubuntu 24.04 上运行同一隔离入口；配置与排查见 [持续集成说明](../../docs/development/CI.md)。

---

## 目录与范围

| 目录 | 范围 |
| --- | --- |
| `api/` | 应用装配与生命周期、路由契约、记忆导航、最近会话、鉴权以及路由与服务边界 |
| `core/` | 配置边界与持久化、启动迁移日志、SessionPersona 基础 |
| `conversation/` | 分叉边界、Prompt、模型参数、对话回合、角色状态与上下文压缩 |
| `conversation/prompting/` | 角色卡 Prompt DSL 与示例兼容、完整消息快照、Token 范围估算 |
| `conversation/group/` | 群聊创建、导演、候选、后台恢复、个人可见历史、节奏/旁观与成员状态/记忆链路 |
| `memory/` | 记忆提纯、事件缓冲、版本替代、整理原子性/撤销/分支快照、离线检索和图谱一致性 |
| `infrastructure/` | Alembic 迁移、头像/缩略图清理、音频缓存恢复、Embedding 失败、模型日志与 Outbox 一致性 |
| `lorebook/` | 世界书触发、位置语义与过滤规则兼容 |
| `parsing/` | 角色卡、CHARX/ZIP 导入与回复 XML/流式解析 |
| `tts/` | 语音文本预处理、本地缓存原子写入与 HTTP 传输 |
| `support/` | 供 `memory/`、`conversation/group/` 及迁移测试复用的共用夹具与模型替身（不含 `test_*` 用例） |
| `manual/` | 旧式场景脚本、真实服务抽查与本地文件检查，只显式运行 |

---

## 按领域覆盖的重点回归

### 1. 配置、启动、API 与架构边界
- **配置与启动迁移**：`core/test_config_boundaries.py` 与 `api/test_application.py` 在独立进程和隔离副本中验证 Schema/Settings 模块导入不读运行文件、兼容入口不隐式写盘、取得运行权后先保存再迁移、保存失败释放运行权；`core/test_migration_logging.py` 验证重复迁移不破坏宿主 Uvicorn 日志与整理诊断日志。
- **路由边界与文档校验**：`api/test_session_access_architecture.py` 自动扫描全部路由及 `services/` 中带 `db` 和标准资源参数的公开函数，验证单聊与群聊隔离（共享算法需声明 `@session_kind_agnostic`，群聊专用需声明 `@group_session_operation`）；`api/test_api_documentation.py` 校验 `API_TABLE.md` 与 `scripts/api_documentation.py` 清单的领域文档路由覆盖及 JSON 请求样本（`python -m tests --group api --pattern test_api_documentation.py`）。
- **用量总览**：`api/test_dashboard_api.py` 核对鉴权、聚合与日期校验，`infrastructure/test_token_usage.py` 和 `test_llm_usage_migration.py` 核对用量解析、记录和迁移。
- **静态资源与缩略图**：`api/test_avatar_thumbnails.py` 与 `api/test_static_asset_auth_contract.py` 覆盖按需 WebP 缩略图、缓存头及静态资产免鉴权/音频受保护契约。

### 2. 单聊、Prompt 编译与上下文
- **Prompt 编译与快照**：`conversation/prompting/test_prompt_compilation_snapshot.py` 对照 `fixtures/prompt_compilation_snapshots.json` 逐字检查完整消息（覆盖角色卡宏、混合示例、分支、动态状态、世界书和群聊协议）；`conversation/prompting/test_character_prompt_compatibility.py` 与 `test_prompt_token_estimator.py` 覆盖 DSL 与 Token 范围估算。
- **提示词缓存与压缩**：`conversation/prompting/test_lorebook_cache_friendly.py`、`infrastructure/test_prompt_cache.py` 检查世界书位置和缓存断点。`conversation/test_context_compression.py`、`conversation/group/test_group_context_compression.py` 与 `api/test_model_settings_api.py` 覆盖压缩阈值和设置读写。
- **单聊访问、流持久化与维护**：`conversation/test_single_session_access.py` 验证单聊查询模块不加载生命周期/配置/记忆且严格过滤群聊；`api/test_recent_sessions.py` 覆盖固定查询与稳定分页；`conversation/test_stream_background_persistence.py` 与 `test_chat_maintenance.py` 验证后台流持久化、读取竞争状态标记、维护任务登记与关闭等待释放。
- **上下文压缩与角色状态**：`conversation/test_context_compression.py` 与 `infrastructure/test_context_compression_migration.py` 覆盖单聊滚动摘要、来源修改/删除、失败重试、分支冻结与旧库迁移；`conversation/test_role_state.py` 覆盖单聊角色状态增量、版本保护与分支隔离。

### 3. 多角色共同群聊
- **依赖与调度边界**：`conversation/group/test_group_service_dependencies.py` 静态检查 `services/conversation/group/` 全部导入禁止循环依赖；`test_group_history.py`、`test_group_candidate_state.py`、`test_group_dispatch.py`、`test_group_generation_cleanup.py` 覆盖个人历史隔离、候选状态机与检查点不跳步、独立业务调度与旧裁决执行清理。
- **共同群聊流程与恢复**：`conversation/group/test_group_generation.py`（隔离原型）、`test_group_shared_chat.py`、`test_group_round.py`、`test_group_director.py`、`test_group_director_prompts.py`、`test_group_operations.py`、`test_group_background.py` 覆盖 A→B→A 回应、`basis` 权限、导演预算/取消、任务执行令牌、断连恢复与 `resource_paused` 续接。
- **动态成员和实时回复**：`conversation/group/test_group_dynamic_members.py` 覆盖人数、共同设定、暂离、退场和归队，以及成员变化后的续接与可见性。`test_group_streaming.py` 覆盖实时事件、迟到订阅、取消、超时与慢消费者降级。
- **旁观、校正与预览**：`conversation/group/test_group_observe_and_pacing.py` 覆盖旁观继续聊与软性节奏档位；`test_group_manual_state_and_memory.py` 覆盖成员状态与群内本地记忆手动校正；`test_group_context_compression.py` 覆盖群聊滚动压缩；`test_group_memory_recall.py` 覆盖短问题召回；`test_group_preview.py` 检查 M3-D 只读预览路由与 CLI 5 个共同群聊离线场景（详见 [群聊 M3 联通验收](../../docs/testing/group-chat/M3_DIRECTOR.md) 与 [群聊 M4 交接](../../docs/testing/group-chat/M4_ROUNDS_AND_RECOVERY.md)）。

### 4. 长期记忆、事件缓冲、整理与图谱
- **提取、事件与重试**：`memory/test_memory_card_extraction.py`、`test_memory_write_admission.py`、`test_memory_processing_status.py`、`test_memory_extraction_jobs.py`、`test_memory_retry_worker.py` 覆盖写入专用查重、`same/replace/coexist` 替代、后台任务租约与关闭清理；`test_memory_event_buffer.py` 与 `test_event_retention.py`（`fixtures/event_retention_cases.json`）覆盖进行中事件跨批缓冲与阶段保留。
- **存量整理与质量工具**：`memory/test_memory_consolidation.py` 覆盖按类型送检、预览/编辑/应用/撤销与分支快照；`memory/test_memory_quality_tool.py`（`fixtures/memory_quality_cases.json`）覆盖质量验收工具离线回放与 HTML 报告（用法见 [记忆整理质量验收](../../docs/testing/MEMORY_QUALITY.md)）。
- **图谱与联合检索**：`memory/test_joint_retrieval.py`、`test_memory_fact_semantics.py`、`test_graph_memory_consistency.py` 覆盖语义种子扩图、支持卡回查、分叉与替代证据失效。

### 5. CHARX 导入、TTS 与基础设施
- **解析与 CHARX**：`parsing/test_parser_boundaries.py` 验证旧 `services.parse` 兼容导出与子模块独立导入；`parsing/test_charx_import.py` 与 `infrastructure/test_charx_upload.py` 覆盖鉴权前零读取、流式流量限制、动图多帧（300 帧与累计像素预算）保留、幂等回执与文件回收。
- **TTS 缓存与传输**：`tts/test_tts_cache.py`、`test_tts_transport.py`、`test_tts_preprocessing.py` 与 `infrastructure/test_audio_files.py` 覆盖无 I/O 文本规则与安全回退、`.tmp` + `os.replace()` 原子写入、消息缓存重建与日志脱敏。
- **日志、Outbox 与客户端初始化**：`infrastructure/test_llm_logging.py` 与 `test_logging_context.py` 覆盖跨 chunk 密钥脱敏、异步文件轮转与任务编号上下文；`infrastructure/test_outbox_worker.py` 与 `test_vector_outbox_consistency.py` 覆盖同一工作线程执行、租约恢复与向量一致性；`infrastructure/test_client_initialization.py` 验证延迟初始化 ChromaDB 与 Embedding；各 `infrastructure/test_*_migration.py` 使用 `tests/support/migrations/` 夹具验证 Alembic 升降级与有损降级拒绝。

---

## 手动场景

`tests/manual/` 下的脚本统一使用 `manual_*.py` 命名，不参与默认自动发现，仅用于显式运行：

```bash
python -m tests.manual.manual_deepseek_memory_quality
python -m tests.manual.manual_lorebook
```

- `manual_api`、`manual_branching_start_message`、`manual_closed_loop_memory`、`manual_delete_candidate`、`manual_graph_rag`、`manual_independent_lorebook`、`manual_memory_deduplication`、`manual_outbox` 会读写当前配置的数据库或服务；`manual_tts_api` 和 `manual_deepseek_memory_quality` 会调用真实模型；`manual_parse` 依赖脚本内指定的本地角色卡路径。执行前请先阅读脚本源码并准备独立测试配置与数据。
- `manual_lorebook` 是尚未转为 `unittest` 的离线规则检查脚本，保留在此不代表需要真实模型。

---

## 新增与调试约定

- **命名与隔离**：新增自动测试使用 `test_*.py` 放到对应领域目录（子包需保留 `__init__.py` 以便递归发现），全部自动用例须使用临时数据库及模型/向量替身，禁止调用真实在线服务。
- **夹具与数据目录**：共用辅助类放入 `support/`（不继承 `unittest.TestCase`、不含 `test_*` 方法，不反向导入业务测试类）；固定测试样本放在 `fixtures/`，通过 `tests.FIXTURES_DIR` 与 `tests.BACKEND_DIR` 定位，不在包 `__init__.py` 修改应用配置或启动服务。
- **单步调试**：需要保留现场或单步调试时，可在准备好独立测试配置的数据环境中直接运行标准入口，例如 `python -m unittest tests.memory.test_memory_versioning -v`（注意直接运行 `unittest` 会跳过临时工作区隔离）。
