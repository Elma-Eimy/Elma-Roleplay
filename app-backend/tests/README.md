# 后端测试

自动回归按职责分组，沿用标准库 `unittest`。使用当前后端虚拟环境，在 `app-backend/` 目录执行命令。统一入口 `python -m tests` 默认在测试模块不少于 4 个时启用最多 4 个隔离工作副本并行执行（可通过 `-j 1` 切回单进程串行），并在测试 SQLite 连接与群聊夹具上启用 `PRAGMA synchronous=OFF`、`PRAGMA temp_store=MEMORY` 及进程内模板基线库拷贝以缩短运行耗时（不影响生产代码）。

## 自动回归

`core/test_config_boundaries.py` 在仅复制源码的临时目录和独立进程中检查 Schema/Settings 类导入不读运行文件、兼容入口不创建或回写 YAML、构造与重新绑定只规范化内存，以及显式保存幂等、失败可重试、设置更新与启动保存共享持久化基线；另执行真实 Alembic 升级，验证临时数据库可建且 YAML 不变。`api/test_application.py` 检查应用创建不保存配置、取得运行权后先保存再迁移，以及保存失败释放运行权且不启动迁移和 Worker。原配置模型、并发更新与原子保存故障回归继续保留；隔离入口完整复制 `core/`、`application/` 和 `tests/`，无需扩展复制清单，不读取开发配置或数据库。

缓存原子写入回归覆盖写入中途失败和替换失败保留旧缓存或保持目标缺失、正常异常收尾移除临时文件、同名并发写入只发布完整音频，以及同步/异步发布失败时不回写 `audio_path`、不提交或启动清理。通过阻塞写入的线程与临时目录验证可见性，临时文件不参与 MP3 淘汰；新增 4 项回归在直接覆盖文件的旧实现下均失败。

`tts/test_tts_cache.py` 检查缓存模块独立导入和文件操作不初始化配置、模型、HTTP 或数据库，固定 p2 命名与显式版本/语速格式，验证原清理入口按修改时间淘汰、保留非 MP3 文件，以及单文件删除失败后继续清理且日志不含异常正文。`test_tts_transport.py` 另覆盖消息缓存缺失、空文件和绑定不匹配时重建，写文件失败不绑定，提交失败保留已写文件且不刷新或启动清理，以及禁用与缺失消息的校验顺序；这四项行为回归在缓存拆分前后均通过。事务提交继续使用调用方 Session，未改为线程间共享。

`tts/test_tts_transport.py` 使用 HTTP 替身验证同步/异步请求的认证头、目标音色、语速省略与显式传递、提炼正文，以及直接音频和 Base64 响应；另覆盖 HTTP/网络/结构/解码失败保持原异常与日志脱敏、单次请求不重试、消息绑定前文件已写入、异步客户端在提交后关闭，以及取消后关闭客户端且不写音频或绑定。四项行为回归在拆分前后运行对照；独立导入回归另确认适配器不加载配置、数据库、HTTP 客户端或原服务。所有请求为模型/HTTP 替身，文件仅写入临时目录，隔离副本沿用完整复制 `services/` 与 `tests/` 的范围。

`tts/test_tts_preprocessing.py` 使用模型与 HTTP 替身检查台词提炼、压缩重试、无台词结果、安全回退和日志脱敏。另验证独立文本策略在不加载配置/模型/HTTP/数据库的子进程中执行，原服务继承方法与实例覆盖保持有效，普通文本及消息绑定的既有 p2 缓存命中不触发预处理、语音请求或数据库提交。`infrastructure/test_audio_files.py` 继续覆盖旧音频下载与恢复，群聊消息在创建缓存前拒绝的规则由 API 边界回归验证。源码与测试仍由隔离入口完整复制，不访问真实语音服务或开发缓存。

`conversation/test_single_session_access.py` 验证单聊查询的兼容导出、详情缺失/无 Persona 行为、群聊拒绝、一次会话加载、调用方写事务保留，以及当前故事历史与跨故事候选隔离；独立进程确认查询模块不加载生命周期服务、配置、数据库或记忆模块。`api/test_recent_sessions.py` 保留最近会话固定两次查询和稳定分页回归；`test_stream_background_persistence.py` 在新查询模块注入生成结束，继续检查历史查询期间释放锁时响应仍标记待完成。相关源码和测试继续由隔离入口完整复制，无需扩展复制范围。

`parsing/test_parser_boundaries.py` 验证旧 `services.parse` 的函数、正则与别名继续指向领域实现；独立进程分别导入角色卡与回复解析模块，确认不加载对方、兼容入口、配置或数据库模块。角色卡/PNG/CHARX、XML 容错、状态增量及流式前缀由 `parsing/` 既有回归覆盖，Prompt DSL 与聊天流输出仍由对话回归验证；隔离副本继续完整复制 `services/`、`scripts/` 和 `tests/`，无需扩展复制清单。

记忆测试的共用数据、模型替身和辅助断言放在 `tests/support/memory/`；群聊迁移的旧库、种子数据、快照和版本锚点放在 `tests/support/migrations/`。这些夹具类不继承 `unittest.TestCase`，也不包含 `test_*` 方法。记忆及群聊迁移测试从 support 导入夹具，不导入其他测试模块；保持测试类名与方法名稳定，迁移夹具通过 `addCleanup` 释放临时库和补丁。统一隔离入口仍完整复制 `tests/`，无需单独扩展复制清单。

`infrastructure/test_llm_logging.py` 验证日志默认关闭、同步/异步流故障隔离、原始异常与取消保持、跨 chunk 密钥脱敏、超大输出缓冲及 UTF-8 并发轮转上限；另注入慢写盘与慢关闭，检查异步聊天、流结束及生命周期关闭期间事件循环仍可推进，重复取消等待日志线程失败收尾。`test_logging_context.py` 验证任务编号嵌套复用、异步隔离、函数签名及宿主处理器故障隔离。配置回归覆盖启动配置和无界保留参数拒绝，TTS 与 Outbox 回归检查错误日志不带正文，`conversation/test_stream_background_persistence.py` 故障注入确认日志写入失败后回复仍落库且锁释放。所有文件写入临时目录，不使用开发日志、数据库或真实模型；测试副本仍完整复制 `application/`、`core/`、`services/` 和 `tests/`。

`infrastructure/test_outbox_worker.py` 使用临时 SQLite 验证数据库操作、外部执行及 Session 关闭归属同一工作线程，写锁等待期间事件循环心跳仍可推进，取消与重复取消等待当前任务持久结果及清理，并保留后续待处理任务。另覆盖取消期间失败的退避记录、过期租约恢复及重试冷却；向量最新值、删除和失败重试由既有 `test_vector_outbox_consistency.py` 验证。不访问真实向量服务或开发数据库，隔离副本复制范围保持原样。

`memory/test_cognition_service.py` 使用临时 SQLite 和模型替身验证无事务模型调用、消息编辑/删除/候选切换导致的过期结果丢弃、分支隔离与边界变化、并发发布、进度不回退、新消息保留及失败回滚。`conversation/test_chat_maintenance.py` 验证非流式入口登记、模型调用期间重复取消关闭仍等待数据库会话清理、线程失败收尾与生命周期登记表重建；流式断连后的维护登记由 `conversation/test_stream_background_persistence.py` 覆盖。测试不访问开发数据库或真实模型，新增模块沿用隔离入口复制整个 `application/`、`services/` 和 `tests/` 的范围。

`conversation/group/test_group_service_dependencies.py` 静态检查群聊包全部模块的导入关系，包含函数内相对导入及包内绝对导入，拒绝循环依赖；修改前用例能检出历史、检查点和导演之间的循环。`test_group_history.py` 另验证共用个人历史和操作者状态投影沿用调用方写事务，读取后仍能整体回滚调用方修改；既有回归继续覆盖不可变 DTO、候选与个人可见边界、待提交/已 flush 事务拒绝和失败续接。隔离副本继续完整复制 `services/` 与 `tests/`，不使用开发库或真实模型。

`conversation/group/test_group_dispatch.py` 验证新候选在审计清空后仍能预览、续接和进入下一轮，结束检查点零调用恢复、业务调度损坏拒绝、旧候选兼容，以及审计写入失败时调度和回复原子回滚。`infrastructure/test_group_dispatch_migration.py` 验证旧数据不回填、组合归属约束、升级失败回滚及有损降级保护；均使用临时库和模型替身。

`conversation/group/test_group_candidate_state.py` 检查终态不能被迟到步骤覆盖、持久检查点不能跳步、导演结束与旧条数限制分离，以及失败续接保留已保存的结束决定。事务回滚、版本竞争和执行作用域继续由群聊后台与生成专项覆盖。

`conversation/group/test_group_generation_cleanup.py` 验证仅派发导演调度和 XML 角色生成、空白及旧 JSON 输出一次失败、旧快照可读但内部续接在模型调用前拒绝，以及被删除阶段不能通过旧策略或角色 JSON 参数重新启用。旧格式转换、纠正重试、亲历审查与待回应审查的执行测试已随实现删除。

`conversation/group/test_group_shared_chat.py` 覆盖 A→B→A、A→A→B 回应较早消息、目标权限校验、失败前缀保留与续接；`test_group_turn_plan.py`、`test_group_units.py` 保留旧存储的私密权限与来源边界回归。记忆提纯测试以直接构造的历史权限夹具验证隔离，不再借助旧裁决执行链生成测试数据。离线结果不能代替真实角色卡、模型或移动端验证。

`conversation/group/test_group_units.py` 另覆盖个人投影保留单元类型、其他成员资料不占用用户消息身份、可见窗口的局部顺序，以及首个角色的发言依据不虚构其他发言者。真实交互的改进与残留分别记录在[群聊 M4 验收](../../docs/testing/group-chat/M4_ROUNDS_AND_RECOVERY.md)，离线断言不代表模型语义已全部通过。

`conversation/group/test_group_preview.py` 检查 M3-D 的真实群聊路由、SQLite 只读写入拒绝、预览白名单、H5 静态资源挂载和生命周期禁用；CLI 子进程用本机 HTTP 读取失败前缀，限时退出后端口释放。导演 CLI 专项现覆盖 5 个共同群聊离线场景，包含预期失败和候选版本/终止原因交接。H5 与真机方法见[群聊 M3 联通验收](../../docs/testing/group-chat/M3_DIRECTOR.md)。

`conversation/group/test_group_units.py` 验证 M3-C 用户码点范围、角色单元知情、心理仅作者可见、过滤后窗口、一次状态重放、v2 最终输出契约与世界书输入；同时覆盖调度先落库、审计原子回滚、版本竞争、取消、正常停止及 Outbox 删除回滚。`infrastructure/test_group_units_migration.py` 使用虚构旧库验证原文和权限回填、组合约束、级联、升级失败回滚及有损降级拒绝。内部整轮默认 v2；旧执行权专项显式使用 v1 替身，CLI 的 8 个场景使用 v2。

`conversation/group/test_group_round.py` 验证 M3-B 任务/会话执行令牌、伪造与过期拒绝、整轮模型及采样/历史窗口冻结、调用预算和超时，并用本地 HTTP 200 替身走通默认 SDK 客户端的完整轮次。关闭专项使用真实运行权，验证重复取消时仍等待角色清理和已派发数据库线程，期间拒绝新任务及第二进程运行权。`infrastructure/test_group_model_client.py` 仅连接本地 HTTP 500 替身，检查整轮客户端及 M2 单步调用各只发一次请求、不改普通单聊默认选项，以及客户端清理期间取消不会覆盖已完成结果。分别用统一入口选择对应文件执行，不访问真实模型。

`conversation/group/test_group_director.py` 检查导演调度 JSON、可执行成员、私人基线排除、预算、取消和 revision 竞争；CLI 子进程回放 5 个共同群聊场景到只读 HTTP 报告。`test_group_director_prompts.py` 检查仅允许调度阶段，拒绝已删除阶段，保护本轮前缀及历史预算。两者均使用临时库和模型替身，不代表模型语义通过。

`conversation/group/test_group_round.py` 验证导演与角色两类调用的超时、迟到响应、取消和最终提交；诊断开关或诊断读取失败不改变实际生成终态，取消仍等待线程完成。

`conversation/group/test_group_generation.py` 用假模型检查角色实际收到的完整输入，覆盖秘密与世界书隔离、用户原文、A → B → A、各自状态重放、已确认所选版本、同名身份、缺失知情记录、超长共同背景、无事务外部调用、取消等待持久化、提交失败与迟到结果。含从内部生成到只读轮次 HTTP 的隔离原型；不进入应用 lifespan，不调用真实模型或开发数据库。运行：`python -m tests --group conversation --pattern test_group_generation.py`。

审查回归还检查原文中引号/标签的世界书触发及包装字段不触发、取消后线程失败保持取消、失败标记不可写时保留原始错误或取消。故障只注入临时数据库，不调用真实模型。

`api/test_group_session_routes.py` 同时验证只读轮次鉴权、类型隔离、整轮分页、所选候选和失败前缀；接口样本与路由快照由既有 API 文档回归核对。

`conversation/group/test_group_history.py` 覆盖 M2-A 个人历史的成员/候选/轮次隔离、先过滤后限量、缺失知情记录默认隐藏、内部写入的版本竞争和事务回滚，以及新表随整群删除级联。`infrastructure/test_group_round_migration.py` 验证旧值保留、组合外键、循环引用删除、失败升级回滚和非空降级保护；`test_group_runtime.py` 验证运行权互斥、启动顺序和中断候选只标失败、不重发。测试均使用临时数据库，不调用模型。

M2-A 审查回归还覆盖 autoflush 开/关、未 flush 与已 flush 的调用方修改被拒绝后仍保留；后台 Worker 异常和重复取消关闭时，其他 Worker 与聊天流必须清理后才释放运行权。

`conversation/group/test_group_session_service.py` 验证群聊服务的来源冻结、事务与资源归属，覆盖分支/整理、并发修改、角色删除竞争、取消与大样本导入；`infrastructure/test_group_snapshot_migration.py` 验证快照迁移、来源删除独立和非空降级保护。均使用虚构临时数据，不调用真实模型或 Embedding。

`api/test_session_access_architecture.py` 自动核对全部已注册路由，并用没有业务校验的新接口验证默认拦截。它扫描 `services/` 中同时接受 `db` 和标准资源 ID 参数的公开函数、类方法，实例方法绑定真实服务实例后验证群聊请求被拒绝且数据不变；共享算法须用 `session_kind_agnostic` 说明例外，群聊专用服务用 `group_session_operation` 声明类型并验证拒绝单聊资源。扫描依赖标准参数命名，不分析任意对象或字典中的隐式引用；自建数据库会话及按任务 ID 调度的后台入口由 `test_group_session_boundary.py` 等专项回归覆盖。

`memory/test_memory_processing_status.py` 验证只读状态接口不入队、故事隔离、排队与运行计数、重试和取消、缺失故事或 Persona，以及捕获成功时间；候选提交时间由 `test_memory_extraction_jobs.py` 覆盖。`infrastructure/test_memory_completion_migration.py` 检查旧任务升级后时间为空，升降级保留任务。均使用临时库和模型替身。

`api/test_api_documentation.py` 校验根 API 总表与真实路由集合一致，并使用真实请求模型校验每个 JSON 请求接口的文档样本。隔离入口将总表和 `scripts/api_documentation.py` 固定清单中的领域契约复制到临时副本的 `project_docs/`，不读取开发配置或本地草稿；检查边界与样本写法见 [API 维护说明](../../docs/api/README.md)。单独运行：`python -m tests --group api --pattern test_api_documentation.py`。

`infrastructure/test_client_initialization.py` 在隔离副本的独立进程中验证导入服务和创建应用不会构造 ChromaDB 或 Embedding 函数，并覆盖并发首次访问复用、构造失败重试、配置传递及记忆集合与 Outbox 调用边界。测试替换资源构造器，不连接真实向量服务。

`memory/test_memory_extraction_jobs.py` 覆盖外部调用无事务、独立写入、失败隔离与幂等恢复、时间补全、来源独立失效、无新聊天的捕获重试与真实接口状态。`infrastructure/test_memory_extraction_jobs_migration.py` 验证升级回退、唯一处理租约和级联清理；`test_memory_retry_worker.py` 验证关闭时等待工作线程释放资源。

`memory/test_memory_event_buffer.py` 覆盖跨批次事件、事实与承诺直接写入、手动收尾、重启、图谱与 Outbox 原子回滚、来源和分叉边界；`infrastructure/test_memory_event_buffer_migration.py` 验证旧库升级、回退和外键清理。

事件边界回归还覆盖长片段不丢正文、情绪超长时独立保留、容量收尾的完整跨卡依据及失效、未落库依赖拒绝发布和非法下标安全处理。

`memory/test_memory_card_extraction.py` 覆盖写入专用召回、向量未同步时的批内语义去重、低重要性旧卡、分叉与时间边界、关系判断失败回滚及重试，使用本地模型和向量替身。

`memory/test_joint_retrieval.py` 验证语义种子扩图、支持卡回查、去重、摘要映射、预算和故事边界；`test_memory_fact_semantics.py` 验证提纯时间语义及整理保留。`infrastructure/test_memory_fact_migration.py` 使用临时库验证共源字段升降级，不读取开发数据。

```bash
# 全部自动回归
python -m tests

# 只运行一个领域
python -m tests --group memory

# 只运行 Prompt 子分组
python -m tests --group conversation/prompting

# 只运行群聊业务子分组
python -m tests --group conversation/group

# 只运行一个测试模块
python -m tests --group conversation --pattern test_branch_context_boundary.py
```

Windows 未激活虚拟环境时，可将命令中的 `python` 替换为 `.\venv\Scripts\python.exe`。

统一入口会将源码和自动测试复制到临时目录，生成测试配置、占位凭据、头像夹具，并迁移临时 SQLite 数据库，再运行测试。ChromaDB 和音频目录也位于临时目录；不复制开发用的 `.env`、`config.yaml`、数据库或媒体。子进程结束后清理临时目录，发现失败或没有匹配测试时返回非零退出码。

`core/test_migration_logging.py` 在该临时副本的独立进程中配置 Uvicorn 日志，再执行真实应用内迁移；验证重复迁移不改变宿主日志状态，整理 INFO 诊断仍能输出。它使用现有源码与 Alembic 复制范围，不读取开发库。

测试使用内存/临时数据库以及模型和向量服务替身。新增自动测试时也应遵循这一约定，不调用真实服务。

CHARX 专项：`python -m tests --group parsing --pattern test_charx_import.py` 覆盖非法 JSON、ZIP/图片预算、GIF/APNG/WebP 多帧原字节保留与帧数限制、设定合并/开场选择/独立世界书同步、事务回滚、幂等回执和共享图片回收。上传鉴权/流量限制及迁移分别见 `infrastructure/test_charx_upload.py`、`infrastructure/test_charx_migration.py`。

## 目录

| 目录 | 范围 |
| --- | --- |
| `api/` | 应用装配与生命周期、路由契约、记忆导航、最近会话、鉴权以及路由与服务边界 |
| `conversation/` | 分叉边界、Prompt、模型参数、对话回合和上下文交接 |
| `conversation/prompting/` | 角色卡 Prompt DSL 与示例兼容、完整消息快照、Token 范围估算 |
| `conversation/group/` | 群聊创建、导演、候选、后台恢复、个人可见历史与成员记忆链路 |
| `support/group/` | 共用建库、造数、历史与操作准备、后台模型替身；不包含测试用例 |
| `memory/` | 记忆提纯、版本替代、整理的原子性/撤销/分支快照、离线检索和图谱质量 |
| `infrastructure/` | Alembic、头像清理、音频缓存恢复、Embedding 失败和 Outbox 一致性 |
| `core/` | 配置加载与持久化 |
| `lorebook/` | 世界书触发与兼容规则 |
| `parsing/` | 回复标签解析 |
| `tts/` | 语音文本预处理 |
| `manual/` | 旧式场景脚本、真实服务抽查与本地文件检查，只显式运行 |

## 手动场景

这些脚本保留原先的行为，统一使用 `manual_*.py` 命名，不参与默认自动发现。例如：

```bash
python -m tests.manual.manual_deepseek_memory_quality
python -m tests.manual.manual_lorebook
```

`manual_api`、`manual_branching_start_message`、`manual_closed_loop_memory`、`manual_delete_candidate`、`manual_graph_rag`、`manual_independent_lorebook`、`manual_memory_deduplication`、`manual_outbox` 会使用当前配置的数据库或服务，其中包含写入和删除。`manual_tts_api` 和 `manual_deepseek_memory_quality` 会调用真实模型；`manual_parse` 仍依赖脚本指定的本地角色卡路径。执行前先阅读脚本，并使用独立测试配置与数据。

`manual_lorebook` 是尚未转为 `unittest` 的规则检查脚本；将它保留在这里不表示它需要真实模型。

## 新增与调试

Prompt 回归集中在 `conversation/prompting/`，保留原有文件名和用例。`python -m tests --group conversation` 和全量入口会递归发现这些测试，单文件仍可配合 `--pattern` 运行。子包需要保留 `__init__.py`，否则标准库发现流程可能漏掉其中的用例。

固定快照继续存放在 `fixtures/`，通过 `tests.FIXTURES_DIR` 定位，避免测试目录深度变化影响文件读取。测试包入口只提供路径，不加载测试类或业务服务。Prompt 测试统一从隔离入口运行，不再修改 `sys.path` 支持直接执行文件。

群聊业务回归集中在 `conversation/group/`，全量与 `conversation` 父分组均递归发现。群聊 HTTP 契约仍在 `api/`，迁移和运行权回归仍在 `infrastructure/`；它们直接引用 `support/group/` 的夹具，不借用业务测试类。固定样本通过 `tests.FIXTURES_DIR` 读取，子进程和预览源码目录通过 `tests.BACKEND_DIR` 定位。

共用群聊夹具按职责拆为 `session_service.py`、`history.py`、`operations.py`、`background.py`、`generation.py`、`units.py` 和 `memory_capture.py`。这些普通类不继承 `unittest.TestCase`，只提供准备及操作方法；实际用例通过混入类或显式引用复用，不从其他测试文件导入夹具。`support/` 由现有隔离入口随整个 `tests/` 复制。

`memory/test_memory_quality_tool.py` 覆盖质量验收工具的隔离启动、固定回放、指标边界、HTML 转义和在线凭据替身，不调用真实模型；样本为 `tests/fixtures/memory_quality_cases.json`。人工审阅用法见 [记忆整理质量验收](../../docs/testing/MEMORY_QUALITY.md)。

`memory/test_event_retention.py` 使用 `tests/fixtures/event_retention_cases.json` 回放八批赠书和四批修表，检查十二项已提取事实线索、三批/容量快照后的事件身份、重启及关闭边界。每批只提供新增片段，最后一批省略旧事实，以“只留最后摘要”为失败对照；输出的保留率不代表真实模型首次提取质量。`infrastructure/test_event_checkpoint_migration.py` 检查阶段外键、旧库升级、回退保留正文和身份删除行为。

`memory/test_memory_write_admission.py` 检查高权重长反应归入事件、图谱下标和消息范围、持续状态及承诺保护、无效/歧义关联、超长保留、相容补全的旧条件与联合来源，以及明确取消不携带旧约定。候选门槛外的有限最近邻回归见 `test_memory_card_extraction.py`；测试均使用替身，不调用真实服务。

`memory/test_graph_memory_consistency.py` 覆盖图谱消息与记忆证据、追加版本、分叉隔离、原数组下标关联、`same/replace`、人工修改/删除、整理后证据保留及原子回滚；`infrastructure/test_graph_evidence_migration.py` 验证旧库升降级保留原行且不猜测来源。优先使用隔离入口，不直接运行会写当前库的 `manual/manual_graph_rag.py`。

自动测试使用 `test_*.py` 命名，放到对应领域目录。测试包的 `__init__.py` 保持轻量，公共夹具按实际复用需求提取，避免在包导入时修改应用配置或启动服务。

`conversation/prompting/test_prompt_compilation_snapshot.py` 对照编译器拆分前保存的 `fixtures/prompt_compilation_snapshots.json`，逐字检查 10 组完整消息的内容、角色和顺序，涵盖角色卡宏、混合示例、分支、动态背景、世界书位置和两种群聊协议。快照来自固定虚构输入，不依赖真实模型；有意调整 Prompt 行为时需审查相应快照差异，不自动覆盖基线。

`conversation/test_context_compression.py` 检查滚动摘要与原文连续覆盖、重启、失败重试、来源修改及删除、取消、外部调用期间无事务、分支冻结和只读状态接口。`infrastructure/test_context_compression_migration.py` 检查旧库升级及降级保留，使用临时库；普通回归不调用真实 LLM。上下文装配现在按摘要覆盖范围保留原文，记忆交接测试继续检查长期提纯资格和原有兼容计算函数。

需要保留现场或使用 IDE 单步调试时，可在准备好独立配置的数据环境中直接运行标准入口，例如 `python -m unittest tests.memory.test_memory_versioning -v`。直接运行 `unittest` 会跳过上述临时工作区隔离。
