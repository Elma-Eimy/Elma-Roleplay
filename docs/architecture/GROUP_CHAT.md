# 群聊架构与执行边界

## 共同群聊的生成与读取

新候选使用调用快照的 `shared_chat=true`：正文全文共享，角色复用单聊 XML 契约、示例编译和容错解析，导演选择下一位成员和回应依据，或结束本轮。生成后立即提交完整回复，不再调用用户初判、角色后判、格式转换或亲历审查；检查点保留已提交的发言，页面通过只读 SSE 订阅进度，也可以查询持久回执。

现有 v2 单元表继续存储一个全文单元，权限由程序赋予当时在场的成员，不要求角色输出单元或分类。旧快照缺少该字段时仍按旧规则读取，不重裁或回填权限；旧裁决候选的 HTTP 续接已冻结，只允许明确重新生成新候选。旧角色 JSON 生成、格式转换、纠正重试和发言审查实现已删除；旧快照字段仅保留反序列化与拒绝续接用途，直接服务调用也不能恢复旧执行。

成员提示词预览复用 `build_member_context` 的只读分支及单聊 `PromptPreviewModal`，展示当前所选候选之后的组装结果，不冒充上一条请求存档。模型调用分别记录阶段、作者和耗时。

新捕获的共同群聊候选同时冻结 `reply_target=true`。导演复用已有 `basis` 字段，从该成员当前可用的 `response_sources` 中选定主要回应的用户消息或其他成员发言；`current_turn_counts` 提供本轮实际完成条数。`reply_target=true` 模式下导演的 `members` 列表额外附带经占位符替换和截断的公开 `profile`（仅读取 `personality` 与 `description`，不含覆盖指令、示例与扩展字段）及成员最新 `current_mood`，在存在已确认滚动摘要时附带 `earlier_summary`。选定来源先验证、持久化，再装配为角色动态背景的“本次主要回应对象”，并给出本人本轮发言序号。角色继续只输出单聊 XML，不输出目标、调度或 JSON 单元。可选择较早的消息，不强制回应最后一条，也不允许把自己的旧回复作为回应对象。

消息引用按当前候选、已确认历史和 sequence 边界校验，裁剪导演历史时同步裁剪可选引用；缺失、伪造或不可见的引用在角色调用前失败。续接复用已保存的选人和目标，不重新调度或重放前缀。旧快照缺少 `reply_target` 时按原规则恢复，不自动要求补目标。明确次数与顺序由导演依照用户要求和已完成条数安排，仍受现有执行预算约束，不增加裁决或发言审查调用。

开启明确回应对象时，本轮已保存前缀完整参与导演候选来源与角色上下文，即使历史窗口设为 1，也不会丢掉本轮较早的目标；旧轮次仍受原历史窗口和个人可见边界限制。

[文档导航](../README.md) · [后端架构](BACKEND.md) · [当前功能](../features/GROUP_CHAT.md) · [HTTP 契约](../api/GROUP_SESSIONS.md) · [实施进度](../plans/group-chat/README.md) · [验收索引](../testing/group-chat/README.md)

本页按运行职责说明已接入的群聊机制。阶段方案和交接历史留在规划目录，真实模型质量与真机结论查验收索引；这里描述的校验机制不保证自然语言判断始终准确。

会话类型隔离、共享迁移事务与通用模块边界见 [后端架构](BACKEND.md#会话类型隔离与迁移)。本页群聊服务文件名未写目录时，默认位于 `app-backend/services/conversation/group/`。

## 代码组织与维护入口

群聊会话与执行服务集中在 `services/conversation/group/`，文件名不再重复 `group_` 前缀。调用方从对应模块导入，包内使用相对导入；`__init__.py` 不统一加载服务。历史、检查点和查询服务的既有入口继续保留兼容导出；事务仍由对应业务服务持有，共用校验与投影不提交、回滚或重新取得事务。

| 维护内容 | 模块 |
| --- | --- |
| 创建、来源快照、共同设定、成员变更、删除及只读查询 | `session_service.py`、`query_service.py` |
| 接受请求、后台执行与整轮编排 | `operation_service.py`、`background_service.py`、`round_service.py` |
| 实时事件与订阅 | `stream_hub.py`、后端 `routers/group_sessions.py` |
| 导演、成员上下文、模型快照、状态校正与生成 | `director_service.py`、`context_service.py`、`context_compression.py`、`call_snapshot.py`、`role_state_service.py`、`generation_service.py` |
| 历史、候选、执行校验与检查点 | `history_service.py`、`candidate_state.py`、`execution_scope.py`、`checkpoint_service.py` |
| 共用归属校验、个人历史与操作者状态投影 | `guards.py`、`history_projection.py`、`state_projection.py` |
| 新旧候选前缀校验 | `prefix_validation.py` |
| 业务调度、回应依据及旧协议读取 | `dispatch_service.py`、`turn_plan.py`、`legacy_protocol.py` |
| 可见单元与审计 | `unit_protocol.py`、`unit_service.py`、`audit_service.py` |

共用读取与校验按下图向下依赖。`query_service.py` 还通过 `context_service.py` 复用角色状态与 Prompt 装配；这些装配不会反向读取操作者查询服务。

```mermaid
flowchart TD
    history[history_service] --> guards[guards]
    history --> personal[history_projection]
    history --> state[state_projection]
    history --> prefix[prefix_validation]
    checkpoint[checkpoint_service] --> guards
    checkpoint --> prefix
    query[query_service] --> guards
    query --> state
    query --> prefix
    prefix --> plan[turn_plan]
    prefix --> legacy[legacy_protocol]
    plan --> personal
    plan --> legacy
    personal --> units[unit_service]
    units --> legacy
```

`guards.py` 复用既有会话异常与执行作用域校验，集中提供群聊、成员、候选版本、知情记录和调用方事务检查。`history_projection.py` 在调用方快照内筛选已确认的所选历史与当前候选 sequence 边界，生成不可变个人 DTO；`state_projection.py` 统一轮次、活动请求与操作者能力投影。`prefix_validation.py` 在同一事务内核对新业务调度或旧审计前缀，不写入检查点。旧协议通过显式传入的回应依据解析函数校验引用，不反向导入 `turn_plan.py`。既有历史查询、恢复检查及检查点服务保留兼容入口，内部调用直接依赖实现所属模块。

单聊与群聊共享的访问校验、角色状态和 Prompt 编译仍在 `conversation/` 及其 `prompting/` 子包；成员记忆检索、提纯与本地校正视图在 `services/memory/`（`group_memory_index.py`、`group_memory_capture.py`、`group_memory_view.py` 等），立绘在 `services/media/`，进程运行权和生命周期在 `application/`。测试入口递归复制整个 `services/`，自动发现资源入口的边界回归也递归扫描服务子包。

群聊业务测试集中在 `tests/conversation/group/`，可用 `python -m tests --group conversation/group` 在隔离副本运行。共用建库、造数、操作准备和模型替身在 `tests/support/group/`，由普通夹具类提供，不从其他测试类借用；HTTP 契约、迁移及运行权回归仍按职责留在 `tests/api/` 和 `tests/infrastructure/`。

## 身份与来源快照

群聊使用 `Session.kind` 与 `Session.personas` 数据基础。单聊使用 slot 0，群聊初始 slot 从 1 起按创建顺序分配。新成员使用历史最大 slot 加一，退场不回收编号，恢复归队沿用原 Persona。2–5 人的限制按在场人数计算，slot 可能超过 5。`Session.persona` 只读兼容单聊，对群聊返回空。`services/conversation/session_access.py` 在旧入口读取或修改前检查类型，应用工厂统一将类型冲突转换为 HTTP 409。旧单聊列表在计数和分页前排除群聊；角色被群聊引用时拒绝删除。

`session_service.py` 在写事务中检查活动任务。邀请、退场、归队会递增 `group_revision`。退场写入 `left_at`，暂离只改变发言资格，`director_service.py` 从在场成员中排除暂离者再选择发言人。`query_service.py` 与 `operation_service.py` 分别负责展示续接能力和接受时复核成员集合、待发言者资格。迁移见 `f6a7b8c9d0e1_group_dynamic_members.py`。

`services/conversation/group/session_service.py` 在来源锁与 SQLite 写事务内原子创建群聊及成员快照；快照来源 ID 不设动态外键，删除来源不影响已冻结事实。创建、删除和角色删除通过写事务串行化引用检查，群聊删除与本群资源的 Outbox 登记同进同退。继承快照与群内新卡参与成员独立召回，不进入单聊检索、任务或单聊向量索引。

## 轮次、个人历史与可见单元

原卡成员的公开开场保存到 `group_persona_origins.greeting_content`，导入单聊快照的成员保持 null。创建时替换占位符并纳入起点指纹，不建立伪轮次或自动启动任务。详情和列表返回成员开场，角色动态背景与导演预算读取同一冻结正文；开场不直接进入轮次提纯任务。开场作为已有叙事背景提供，不执行亲历审查。迁移不回填旧群聊，有开场时拒绝有损降级。

`services/conversation/group/history_service.py` 管理内部轮次创建、完整内容与知情结果的原子追加、候选终态及个人历史查询，不调用模型或提供 HTTP 入口。`group_rounds`、`group_round_candidates`、`group_content_items`、`group_content_visibility` 通过组合外键约束同群归属；所选候选使用延迟校验外键解决循环引用，普通业务外键保持开启。新迁移只给旧 Session/Persona 增加目标唯一索引，不重建旧表；非空群聊轮次拒绝降级。

个人历史显式校验群聊、Persona 和当前未确认所选候选，独立 SQLite 读事务内筛选此前已确认的所选成功候选及当前 sequence 边界，按可见性过滤后再取最近 N 项。缺失知情行默认隐藏并报告内部告警；返回不可变 DTO，不附加全群原文、内部状态或隐藏项摘要。v2 DTO 保留获准单元类型并兼容拼接正文；内容 ID 和全局顺序仅供内部溯源，Prompt 只使用个人可见顺序。用户原话独立，其他成员 v2 发言作为明确不含指令的动态历史资料，自己的历史保留 assistant 身份。本轮已见发言者从过滤后历史推导，不附带隐藏活动或权限记录。读取不授予模型执行权；生成前必须在会话锁内校验候选版本后使用输入，并在落库时重新核验。

轮次历史的公开服务入口在接管事务前检查待提交 ORM 修改和底层 SQLite 活动事务，类型预读取禁止 autoflush。若调用方已修改、flush 或显式开启事务，则拒绝操作并保留其事务，不进入内部 rollback 清理；服务只负责自己取得的事务。普通只读预查询形成的 SQLAlchemy 逻辑事务仍可结束后重新取得快照。

`unit_protocol.py` 严格校验用户连续完整码点范围、角色 1–8 个 speech/action/thought 单元和全成员知情覆盖。`unit_service.py` 保存同候选父项下的单元及权限；用户单元只保存原文范围，角色单元保存原始文本。个人查询先过滤单元，再按原顺序合并获准内容；v2 缺失记录按不可见处理，不回退父项全文，thought 即使权限异常也只允许作者读取。父项仍保存一次心情、好感和状态增量，完整自身权限缺失时不重放状态。世界书扫描复用同一份个人正文。

## 个人上下文与角色状态

`context_service.py` 在同一读快照内取得个人历史和自身状态，复用既有角色卡 DSL、示例、世界书和参数准备，返回序列化的不可变调用快照。`prompting.compiler.build_group_messages` 共享单聊编译主体，保留用户原话；新共同群聊（`protocol_version=1`）中其他成员发言采用 `[群成员·角色名]\n正文` 的自然剧本格式（同群重名时自动附加 `#persona_id` 区分），`v2` 仍保留 JSON 事件格式兼容，自身发言仍为 assistant。世界书只扫描个人可感知内容及获准读取的推进请求，不扫描其他私密片段。PHI 与单聊 XML 输出契约后置；内容全局编号不进入角色历史，仅自身历史附带自己的心情和好感变化。

共同群聊的 `context_compression.py` 复用 `context_checkpoints` 和原有前缀指纹（`source_message_id` 为空，删除群聊时级联清理）。对每个已确认的所选候选，按冻结成员表核对父项与单元授权。无冻结名单的旧候选要求实际授权一致且覆盖当前全员，允许保留退场成员的公开授权。个人历史与导演的全员交集一起参与调度，按可见候选集合去重。每轮最多推进一份摘要，写入前复核该视图的前缀散列和旧检查点。导演只读全员交集匹配的摘要。旧私密片段、`thought` 和缺失授权均阻止共享压缩。

`context_service.py` 向成员动态背景提供当前在场名单和本人可见的 `<context_summary>`。没有有效检查点时先按权限筛选，再取最多 500 条原文。已有摘要时保留未覆盖原文和本轮前缀，沿用相同上限。Prompt 预览复用该逻辑。`unit_service.py` 和 `history_projection.py` 批量读取可见单元和权限。

世界书扫描与模型消息包装分别构造：扫描只用个人可见正文原文，共同群聊模型历史中其他成员采用 `[群成员·角色名]\n正文` 剧本格式（旧 v2 仍为 JSON 身份），自身历史采用 assistant XML。不能拿转义后的模型消息扫描，否则引号、标签等关键字会漏触发，身份字段或 status 标签也会误触发词条。

群聊状态从不可变入群起点（或无轮次时经手动校正的 `session_personas.role_state_base`）及已确认所选候选、本轮当前候选中较早的自身增量与手动校正重放，不受历史窗口截断影响。`role_state_service.py`（配合迁移 `e2f3a4b5c6d7`）负责处理 `PUT /group-sessions/{session_id}/members/{persona_id}/role-state`：校验群版本与采纳轮次/候选版本后，无轮次时写入 `session_personas.role_state_base`，最新轮次处于 `awaiting_confirmation` 时以合并后的 tombstone 补丁写入 `group_round_candidates.role_state_manual_json`（保留显式 `null` 清空语义），不修改只读的 `group_persona_origins.initial_state_json`。`context_service._member_state()` 跨轮按候选顺序叠加手动校正，同轮切换或撤回严格隔离。共同设定优先于来源初始场景，但作为可长达 20000 字的背景独立提供，不能塞入限长 300 字的 scene；后续自己的 scene 增量继续生效。群聊 `state_update.characters` 只允许自己的角色卡名称，不能修改其他 Persona；不覆盖起点、不进入单聊消息或记忆任务。

## 导演、回合计划与审计

`turn_plan.py` 提供成员可用来源与已冻结回应目标；旧裁决的审计读取和前缀解析集中在 `legacy_protocol.py`。新候选不启用旧请求分类或审查策略；导演从当前成员可用来源选择回应目标，角色只接收选定正文和本人发言序号。

`director_service.py` 只构建 `next_action` 模型请求，输出选人或结束的简单 JSON；用户初判、发言后判和经历审查请求入口已删除。导演读有效候选正文、共同设定、成员 ID/名称及公开简介/心情（如启用 `reply_target`），以及由 `call_snapshot_json` 冻结的 `pacing` 软性节奏档位与 `current_round_mode`（`message` / `observe`），不读角色卡私密字段、来源聊天、私人认知或状态。旧知情 JSON 的纯解析器用于历史数据校验，不派发模型。

导演载荷优先保留本轮完整前缀、可选回应引用与阶段字段。若共同设定和开场导致超限，按 JSON 转义后长度节选各段首尾并标记 `background_incomplete`，不改变角色输入或存储。旁观首步若因裁剪丢失全部历史回应依据，按原可回应范围恢复最近一条完整历史，重算各成员引用和背景预算。较早历史按完整项取舍，本轮仍无法容纳时返回 `context_budget`。`scripts/group_chat_prototype/` 也只回放导演调度和单聊 XML 角色生成，复用正式内部编排。用法见[工具说明](../../app-backend/scripts/README.md)。

共同群聊开启 `reply_target` 时，导演可在本轮已完成的成员发言上看到 `reply_to`。服务按当前会话、候选和版本批量读取已完成的 `GroupDispatch`，以发言序号和成员编号对应原文。只有目标仍在裁剪后的较早记录中、属于该成员的可用来源且并非旁观空消息，才标注引用。字符预算不足时整体省略标注，保留相同的原文与可选来源。标注仅供导演判断接话关系，不保证问题已答完，不传给角色，也不改变调度输出或存储格式。

`audit_service.py` 保留原审计表和阶段名，程序构造全员知情结果并与用户项、完整发言原子提交；这些存储记录不代表调用裁决模型。调度先保存再调用角色，结束决定与终态原子提交。正常终止与生成失败分开记录，不保存 reasoning 或未通过草稿。

迁移 `b0d1e2f3a4b5` 在原 head 后追加 Candidate 协议/终止字段、单元/知情表和导演审计表。旧项回填一个单元，按 Python 码点映射原文并照抄既有权限，不重新判定；旧数据仍以 v1 权限为准。组合外键限制同候选和同群归属，删除级联与 Outbox 事务共同回滚；存在 v2 候选、终止原因或审计时拒绝有损降级。数据版本只用于历史读取，不再决定角色输出格式；生成与旧候选提示词预览统一使用单聊 XML，已删除旧 JSON 输出契约及其覆盖入口。

## 执行权、预算与取消

角色只调用一次模型，使用 `services.conversation.reply_parser.extract_xml_block` 复用单聊正文、status 与 state_update 容错解析；示例与自身历史同样编译为 XML。截断、空正文或退役的 units/status JSON 封套明确失败，不再调用转换器、纠正模型或亲历审查。状态只作用于发言者本人，其他成员的旧结构化历史仅是经过权限过滤的输入资料。

`round_service.py` 在整轮内持有任务执行令牌；`call_snapshot.py` 冻结角色及独立导演模型（`group_director_model` / `group_director_thinking_mode` / `group_director_reasoning_effort`，记录 `independent_director` 标志）、用户选择的思考强度、成员采样、配置输出上限、历史预算以及会话当前的聊天节奏档位 `pacing`（`concise` / `balanced` / `lively`）。删除为旧 JSON 协议额外提升 16384 token 和强制 low 审查参数的逻辑。新候选 `output_attempts=1`、`experience_guard=false`、`turn_policy=0`，这些旧字段只为快照读取兼容保留。

新候选冻结 `director_ending=true`：角色完整回复保存后检查点保持 next_action，由导演基于更新后的历史继续调度。旧 max_steps 只保留请求和快照兼容，不用于截断新候选。每次执行的资源保护为最多 64 次模型调用和 300 秒，耗尽时通过原失败存储加 `resource_paused` 标记暂停；轮次不确认、前缀不重放，显式继续重新取得执行预算。

导演结束时先保存 finish_reason 和 finish 检查点，最终提交失败可零调用恢复。旧快照缺少新策略时，原条数、完成检查点与续接预算不变。专属客户端继续禁用 SDK 重试，分别记录导演和角色调用耗时，模型调用均在数据库事务外执行。

`generation_service.py` 在落库前复核运行权、候选版本和状态，正文、自己的状态增量与程序赋予的全员知情原子提交。取消等待已派发数据库线程结束后释放锁，保留已经保存的回复前缀；迟到结果不能修改已推进的版本。旧权限表、单元表和状态重放保留，不重裁、不清库，也不把旧候选悄悄转为共同群聊。

取消优先于等待期间发生的普通数据库异常，线程结束后仍传播取消。另存失败状态的操作若也失败，只记录异常类型，不替换原始生成错误或取消，不输出 SQL 正文参数；无法持久化的 generating 候选由后续启动中断处理收敛。

整轮失败由 `group.round_service` 统一标记并取得该次实际提交的 revision，内部角色步骤不重复结束同一候选；独立单步入口仍负责自己的失败标记。发言保存后收到取消会把明确提交版本交回整轮，再按该版本清理。失败写入遇到版本竞争或不可写时保留最后接受的版本，不将外部推进误报为本次成果。

每次模型返回后同时检查整轮与单次绝对截止时间，适配器捕获取消后返回的迟到结果也按超时拒绝。隔离诊断读取失败只产生 diagnostic_error_code，不改变成功候选；报告将 input_collection 标为未通过。取消仍等待诊断线程结束并传播，原始异常正文和 SQL 参数不进入诊断错误码或日志。

## 候选生命周期与执行校验

`candidate_state.py` 集中管理用户项保存、调度保存、发言保存、结束决定、成功、失败和续接对应的候选状态、检查点及 revision 推进。转换前检查当前状态和适用的检查点，拒绝迟到步骤改写终态；该模块不查询数据库、不提交事务，也不代替会话、候选归属与版本校验。候选创建的初始版本和启动时的批量中断收敛仍由创建及生命周期入口处理。

`execution_scope.py` 管理任务与持久目标的绑定、执行权校验和活动操作查询。历史写入与会话删除直接使用此层，不反向调用操作接受服务。`checkpoint_service.py` 保留原作用域符号的兼容导出；后台派发和数据库线程包装直接使用新的执行校验模块。

历史、检查点和操作接受服务继续拥有各自事务：正文、审计、候选转换、会话版本、选择和请求回执按原规则原子提交。内部单步与后台执行共用候选转换；后台失败保留已保存的结束决定以支持零调用恢复，内部入口沿用清理结束原因的旧行为。后台启动只在读取推进状态时校验一次完整前缀。

内部单步与后台编排入口仍独立，旧权限与调用快照继续用于历史兼容；HTTP 保持原有契约，历史查询和状态全量重放仍沿用现有实现。

## 业务调度与旧协议兼容

新共同群聊候选在创建时固定 `dispatch_version=1`，`group_dispatches` 按候选及内容 sequence 唯一保存发言成员、回应引用、调度原因、接受版本和完成版本。`dispatch_service.py` 负责读写这份业务决定；发言保存时在同一事务标记对应调度完成，并推进正文、状态和候选版本。调度只在原候选、成员与可见历史边界内生效，不扩大知情范围。

角色上下文直接读取当前未完成调度的回应引用，续接按内容、单元权限和业务调度检查前缀，不从审计反推发言成员或目标。缺失、损坏的业务记录拒绝续接，不回退审计修补。新候选的用户全文投影不再读取用途分类审计。成员提示词预览仍允许查看未被当前调度选中的成员，其预览不冒用其他成员的回应目标。

`group_director_steps` 继续在原事务内记录审计镜像，保留阶段名以便对照调用历史；新候选恢复不依赖这些记录的存在或编号连续性。审计写入失败仍使原事务回滚。没有新增清理审计的公开接口，单元表、权限表和原检查点名称继续保留。

迁移 `b9b0c1d2e3f4` 追加候选版本标记与独立调度表。现有候选固定为 0，不回填业务调度、不重裁权限；旧候选通过 `legacy_protocol.py` 保留原审计恢复规则，旧裁决生成仍禁止执行。升级失败整体回滚，存在版本 1 候选或独立调度时拒绝有损降级。内部整轮与后台入口的新共同群聊都保存业务调度，并按同一检查点规则推进。

## 后台操作、检查点与查询

`stream_hub.py` 在进程内维护活动请求的实时快照和订阅队列。群聊路由按群和请求 ID 订阅，已结束的请求直接发送终态。生成中的正文和思考片段可实时展示，完整回复提交后才通知已保存。慢消费者或通道不可用时返回 `fallback`，由客户端查询持久回执。关闭订阅只停止接收，主动停止走独立的取消操作。事件字段见[群聊 API](../api/GROUP_SESSIONS.md)。

`operation_service.py` 提供内部 send/select/discard 接受事务，以会话 `group_revision` 和所见候选版本防止迟到写入。发送支持普通消息（`mode="message"`）与旁观继续聊（`mode="observe"`，配合迁移 `d1e2f3a4b5c6` 为 `sessions.group_pacing` 与 `group_rounds.user_mode` 持久化；`observe` 模式下允许空用户文本，单位协议、来源规划、Prompt 编译、语义召回、提纯与上下文压缩均安全跳过空输入）。接受下一消息（或发起旁观继续聊）时，确认旧成功轮次、新建无知情草稿和 queued 回执一起提交；指纹统一省略值与 inherit，正文保持逐字一致；首次接受前核对请求选择与全部冻结参数，同 UUID 与规范化请求优先返回已有回执，不重新解析后来变化的默认配置。撤回保留轮次及回执，旧个人/导演查询和轮次列表排除撤回内容；旧执行入口不能修改持久活动任务。该层不自行启动模型任务，公开入口通过群聊路由接入后台服务，另有 `PUT .../title`（修改群聊标题）与 `PUT .../pacing`（修改软性聊天节奏，不影响已有候选快照）独立短事务接口。

迁移 `b1e2f3a4b5c6` 追加会话版本、撤回字段、候选检查点/参数和 `group_round_operations`，不重建历史表；后续迁移 `d1e2f3a4b5c6` 追加节奏与旁观字段，`e2f3a4b5c6d7` 追加成员状态与本地记忆手动校正字段。请求同群唯一、活动任务同群部分唯一，组合外键限制同轮同群；参数只保存白名单与无凭据提供方摘要。启动收敛同时标记遗留操作与候选失败，按会话递增版本；独立后台入口负责检查点推进和续接。新服务和测试沿用现有隔离副本复制范围。

`group.background_service.submit_group_operation` 创建即登记 Worker，再由 Worker 自行取得执行权和独立 Session，接受 send/regenerate/resume 后通过 shield 握手返回回执；运行中的任务记录于 `runtime.operation_tasks[(session_id, operation_id)]`，支持 `cancel_group_operation()`（经 `POST .../operations/{operation_id}/cancel`）主动请求取消并等待检查点收敛为 `failed`（`error_code="cancelled"`）、保留已保存前缀。调用方断连只停止等待，关闭等待已登记任务与数据库线程、客户端收尾。`group.checkpoint_service` 将持久目标绑定到当前 Task、Operation、会话、轮次、候选与 revision，允许执行未选中的新候选，同时保留旧入口的选中限制。内部原型与持久后台操作复用 `group.round_service._execute_round`，没有复制导演或个人协议。

程序赋予用户项全员知情、导演调度、完整发言和最终结束分别原子推进检查点；续接核对原文范围、完整知情、父项与审计，复用未完成调度，不重跑已保存前缀。只有新候选完整成功才在同事务切换选择并结束回执；失败保留原选择。每次尝试派发前提交调用消费与版本，提交后按持久绝对期限重新计算 timeout，响应后核对同一期限，避免慢提交延长调用预算。续接恢复冻结参数并仅使用剩余步数，finish 零调用；同提供方可换凭据，换地址或缺失快照拒绝续接。公开 HTTP 已接入，详情页通过持久 UUID 和 GET 查询恢复已接受任务。

只读轮次路由调用 `group.history_service.list_group_rounds`，面向故事操作者按整轮分页。主历史使用各轮所选候选，包含已保存的失败前缀。重生成期间或失败后还可以通过 `pending_candidate` 查看最新未采用候选的已保存发言。列表不返回 reasoning、知情行或状态增量。该视图可包含操作者看到的全部正文，不能用作角色个人上下文；发送、候选切换与恢复使用独立写接口，不由只读路由处理。

群聊路由使用严格请求模型与现有群聊访问策略，生成操作返回后台接受回执，选择/撤回使用短事务。路径轮次及嵌套候选在接受事务中核对归属；相同请求重放优先于当前版本校验。`group.query_service` 在独立只读事务中查询请求、候选及 current 版本快照，候选 state_preview 明确绑定候选，不修改成员起点。HTTP 能力按运行权可用性返回，旧内部接受原语不自行派发模型；详细响应与错误边界见[群聊 API](../api/GROUP_SESSIONS.md)。

若 GET 查不到本机请求，客户端保留 UUID。用户主动核对时，`operation_service.resolve_group_request` 先尝试读取已有回执，未命中则在会话锁和 SQLite 写事务内再次检查。原请求还未受理且会话版本未变时，仅推进 `group_revision`，使迟到的原提交无法通过 `_observed`。这也会使其他页面基于同一旧版本的写入失效，需要先同步当前轮次。

## 成员立绘快照

`services/media/group_portraits.py` 解析成员起步选择与候选快照，通过独立 GET/PUT 服务校验资源归属和群聊类型。写操作沿用会话锁、SQLite 短写事务及群/候选版本保护，不进入模型调用或导演审计。接受发送、重生成时，`operation_service.py` 在同一事务冻结当前在场成员的立绘选择；内部历史准备入口使用相同规则。续接不重建快照。

候选表通过 `b7f8a9b0c1d2` 新增 portrait_selections_json，旧行保留 null；旧候选读取不可变入群资料，不能使用后来改变的群内起步选择。轮次与候选查询按角色归属解析现有立绘，资源缺失回退头像；切换和撤回只改变采用关系，未新增图片副本或资源回收任务。

## 成员记忆、成长与局部更正

个人上下文由 `context_service.py` 在读快照中装配。`services/memory/group_memory_index.py` 统一召回发言 Persona 的入群快照与已确认群内卡（其中 `_semantic_query_text` 在 2400 字上限内保底保留短段落原文并拼接长段，避免短问题被旁白长描写挤掉；存在 `basis` 承接同伴发言时，`context_service.py` 同步补充本轮可见用户原文参与召回）；`group_memory_recall.py` 保留仅匹配入群快照的旧策略兼容入口。两者均不访问来源会话。

`services/memory/group_memory_view.py` 负责成员记忆列表浏览，并支撑 `PUT .../memories/{card_id}` 与 `POST .../memories/{card_id}/delete` 手动编辑与软删除群内本地有效记忆（配合迁移 `e2f3a4b5c6d7` 在 `group_recall_cards` 新增 `manual_content` 与 `deleted_at`），变更通过 `OutboxJob(task_type="sync_group_card")` 异步更新或清理 `group_memory_v1` 向量索引；原 `parts_json`、`group_memory_captures.cards_json` 以及继承快照与已替代历史原卡保持只读。

操作者的候选查询复用 `_member_state` 和 `member_insights` 读取成员状态、继承认知及候选冻结范围内的成长。输出只包含认识正文、类型和关系目标，不返回证据引文或 ref；不改变成员起点，不推进后台任务，也不扩大实际角色输入的可见范围。详情契约见 [群聊 API](../api/GROUP_SESSIONS.md)。

新轮次在接受事务内向 `group_memory_captures` 登记上一轮的成员任务。`application/lifecycle.py` 管理群聊提纯循环，`services/memory/group_memory_capture.py` 负责领取、个人取证、记忆模型调用与幂等写入。退出时等待该任务结束再释放数据库运行权。成员成长在同一事务向 group_member_insights 写入带引文的个人认知和关系印象。新候选保存当时可用的结果编号上界，角色生成按成员和已确认轮次读取。统一召回用 group_recall_cards 指向快照或提纯结果中的卡位。SQLite 触发器在写入、级联删除时登记 Outbox；独立的 group_memory_v1 向量集合只提供相关编号。Embedding 查询在读事务之外运行，装配输入时重新检查轮次、采用候选和成员归属。

`services/memory/group_memory_assertions.py` 在模型调用前释放读事务，对成员获准知情的用户原文与角色台词独立分类（将角色台词中误判为 `narration` 的第三人称动作描写严格降级为 `statement` 并保留发言归属，避免整轮提纯重试失败）；请求授权不扩大取证范围。`services/memory/group_memory_facts.py` 校验来源类型、旧卡完整分段与局部更正关系，并在候选卡片上界内计算有效片段。`parts_json` 首次写入后由 SQLite 触发器禁止修改，旧卡原文和父卡向量保持不变。部分撤回的父卡不沿用整卡语义分数；按保留片段做词面匹配。分段、提纯结果和 Outbox 同事务提交，版本竞争整体回滚。迁移 `b6e7f8a9b0c1` 不回填历史正文，已有新版候选或事实数据时拒绝有损降级。

生产提纯在首轮分类后独立复核全量可见原文，包括被标为纯请求的部分。用户现状与执行条件分别取证，已分开的同类普通断言保持独立，相邻更正仍可合并。复核不得静默丢弃已识别更正。未匹配更正须同时保留来源卡与诊断。复核通常增加一次记忆模型调用，格式无效可再复核一次，提取校验仍最多三次，失败任务按原后台机制退避重试。

分类与复核对每条用户原文最多接受 16 段，对每条角色台词最多接受 32 段。漏掉结尾时向模型返回原始引用和遗漏字数，继续要求完整覆盖。若 `prior_facts` 为空，提取提示逐项列出应标记为 `no_target` 的更正引用，仍须单独保存来源卡。

结构化提纯保留原始发言的 `sequence`。分段后按原发言顺序筛选 `relationship_refs`，只列出本人最后一次可用记录之前的对象言行。`group_member_insights.py` 在提示中分别列出对象与本人的引用范围，只允许用本人记录支持 `self`。本人无记录时提示将印象留空，其他可见记录仍可用于提取记忆卡。

关系印象的主引文须来自用户台词或目标成员的可见言行。成员台词分段为 `plan` 时仍可作为评价提议的依据，事实卡继续保留 `planned` 状态。另用 `reaction.ref` 和 `reaction.quote` 核对同轮稍后本人记录的连续原文。反应引文仅在校验时使用，数据库沿用主引文。引文和结论之间的语义关联由提纯模型判断。

任务取得写入权后，按故事顺序对照同一成员已确认且采用的更早轮次，取最近四条个人认识和每个对象的最新印象。对照范围可包含候选冻结后补写的前轮记录，仅用于判重。相同对象或个人认识与关系印象之间的同文复述会被过滤，比较时规范字符宽度、空白和末尾句号。同批有效项继续提交，过滤记为 `insights_filtered`，未匹配更正的诊断优先。

角色生成和提示预览在候选的印象上界内，按对象读取最近两条判断。最新判断带轮次，前一条与其内容不同时附在 `earlier` 中。个人认识仍取最近四条。成员面板、后台提纯和写入判重沿用每个对象一条的视图。

- 结构化提纯只用 `prior_facts` 查找更正目标，最多 12 条。旧整卡查询只供旧提纯流程使用。后台取证传入当前任务编号，除原上界内的卡，还可匹配更早登记且已经完成的同成员自动记忆。查询同时要求原轮次更早、已确认且采用，排除删除及上界外的手工改写。更正只通过本次新卡生效，不回填旧候选。若旧任务在本次取证后才完成，不自动重做已经提交的更正。
- 已冻结分段的记忆只向提纯模型发送有效片段，完整原文留在本地校验引用范围。本人旧声明编号只辅助查找撤回目标，针对其他说话人的异议仍可关联对方的原声明。
- 角色生成不传任务编号，在冻结上界内最多召回 3 条。已验证的用户引文通过 `user_quote` 标注，排除手动编辑、部分撤回、未知来源和角色转述。若入选项均无引文，而其他命中项的引文本身与查询至少有两个共同检索词，保留其中排名最高的一项替代末项。该规则不改动记忆浏览、向量索引或原始记录。
- 可见话题提到对象姓名，或与某次判断至少有两个共同检索词时，按该判断的轮次和双方身份查找已关联的更正、撤回或异议。原有额度内优先保留一条较新的修订，并兼顾直接用户引文。`revision_of` 只标记原轮次与修订方式，完整且来源明确的成员声明可附 `member_quote`。轮次与说话人只用于筛选，仍须核对是否同一件事，不能据此推断成员已改观。

召回排序和优先补入引文、澄清时共用同一套去重规则。正文、类型、时间状态、附注相同的事实还要核对断言类型、说话人、来源是否已知和片段争议状态。已经选中同一事实时，在原位置换入带修订来源的版本。

每次提纯通常最多四张卡。结构化分段有四处及以上明确更正时，每个更正引用占一张，不再另加普通卡。提示与校验依据同一组引用计算额度。超量时校验反馈标明需删减的数量和必须保留的更正引用，沿用现有重试次数。校验 `retract` 时按已验证的原文范围比较新卡正文和旧片段，忽略首尾空白，完全相同就拒绝写入。该检查不判断改写后的语义是否等价。

## 滚动摘要的输入与输出

`group_compression_messages` 在资料中按时间顺序提供旧摘要和新进入压缩范围的对话。已有摘要时，提示模型先归纳旧段落，再写新增进展，按发生顺序区分误解、据此提出的打算和后续澄清。段落数量和篇幅是提示目标，不解析段落结构。单次输出仍完整替换上一版摘要，超过 4,000 字符时沿用原有降级逻辑。用于匹配历史前缀的散列编码保持不变。

## 进程生命周期与隔离预览

`application/group_runtime.py` 将运行权绑定到 SQLite 文件旁的 `.runtime.lock`：Windows 使用 msvcrt 字节锁，其他支持的平台使用 flock。lifespan 先独占运行权，再迁移并将残留 generating 候选改为 failed/process_interrupted、递增 revision，随后启动 Worker；关闭并等待任务结束后才释放运行权。第二个应用进程会在迁移和中断处理前失败，避免误判其他 Worker 的正在执行候选。锁文件保留，锁随句柄或进程退出释放；不自动恢复或再次调用模型。

lifespan 通过 app.state.group_runtime_owner 提供内部运行权，关闭先停止接收新群聊，再取消并等待全部登记任务、持久化和后台 Worker。客户端关闭与数据库线程同样等待清理，重复取消不会提前释放文件锁。v2 使用单元和审计，v1 保留为显式兼容路径。

关闭清理通过独立任务统一取消并等待后台 Worker，再清理聊天流；单个 Worker 已异常退出时也继续处理其余任务。lifespan 的重复取消不会传入该清理任务，清理完成后才传播取消或 Worker 错误并释放运行权，避免后台仍在写库时允许新进程接管。

`scripts/group_chat_prototype/preview.py` 在虚构库回放后提供限时本机预览，复用应用的群聊 GET 路由和按请求关闭的只读 Session；SQLite mode=ro/query_only 与路由白名单共同限制写入，应用 lifespan、迁移和后台任务不在预览中启动。专用 H5 构建副本挂在 `/preview/`，预览期间仍独占数据库运行权，结束后由启动器清理副本。普通 rounds 响应新增所选候选的 revision、finish_reason 与非敏感 error_code，审计 JSON 继续只在内部报告保存。
