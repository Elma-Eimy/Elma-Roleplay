# AI Roleplay Backend Engine

[项目说明](../README.md) · [共享 API](../API_TABLE.md) · [文档索引](../docs/README.md)

后端职责边界见 [架构说明](../docs/architecture/BACKEND.md)，数据诊断与重置命令见 [维护工具](scripts/README.md)。

群聊候选生命周期集中在 `services/conversation/group/candidate_state.py`，执行权与持久目标校验在 `group/execution_scope.py`；业务服务负责事务与关联更新。内部执行和后台操作复用转换规则，保留旧快照读取与既有续接语义，详见[群聊模块边界](../docs/architecture/GROUP_CHAT.md#候选生命周期与执行校验)。共用归属校验、个人历史和操作者状态投影分别放在 `group/guards.py`、`history_projection.py` 和 `state_projection.py`，前缀读取校验放在 `prefix_validation.py`；这些共用模块沿用调用方事务，不反向依赖历史、检查点或操作者查询服务。

群聊成员立绘使用独立的选择服务和候选快照，资源继续复用角色立绘；启动迁移追加快照列，旧候选不回填，非空快照拒绝有损降级。归属、版本与恢复规则见 [群聊架构](../docs/architecture/GROUP_CHAT.md#成员立绘快照) 和 [群聊接口](../docs/api/GROUP_SESSIONS.md#成员立绘)。

新共同群聊使用独立的业务调度记录保存发言成员和回应目标；旧候选保留原审计读取，升级不重裁权限。新增迁移、兼容边界及回滚保护见[群聊业务调度](../docs/architecture/GROUP_CHAT.md#业务调度与旧协议兼容)。

聊天引擎的流式与非流式入口共用生成参数准备逻辑，统一处理请求、角色卡与全局设置的优先级及模型能力适配；Prompt 装配和消息持久化仍由各自服务负责。

单聊回复保存后的记忆与认知维护统一由应用生命周期登记。关闭时停止新增维护任务，等待已有工作线程关闭数据库会话后才释放运行权；认知模型调用期间不持有事务，返回后在短写事务中复核输入来源、故事分支与旧认知状态，过期结果不发布。边界与验证见[后台任务](../docs/architecture/BACKEND.md#后台任务)。

Outbox 的数据库操作与外部执行在同一个工作线程内完成，SQLite 锁等待不会阻塞事件循环。取消会等待当前任务记录成功或失败并关闭数据库会话，尚未开始的任务保留原状态，租约与幂等重试继续生效。

ChromaDB 客户端和 Embedding 函数在首次使用时初始化，分别加锁并在进程内复用；构造失败后可重试。导入服务不会创建这两项资源，其配置与首次使用时的错误处理见 [初始化边界](../docs/architecture/BACKEND.md#启动与请求链路)。

模型选择、思考模式和强度独立配置，聊天使用 `default_chat_model/chat_thinking_mode/reasoning_effort`，记忆、翻译和 TTS 各有独立设置。旧双槽位只供配置迁移与旧请求兼容。配置更新先完整校验并原子写盘，成功后发布运行状态；保存失败明确报错，非法 YAML 不会被默认值覆盖。配置示例与能力覆盖见 [config.yaml.example](config.yaml.example) 和[模型设置](../docs/features/MODEL_SELECTION.md)。

> 基于 FastAPI + SQLite + ChromaDB 构建的私有化部署 AI 角色扮演后端服务。  
> 支持角色深度模拟、长期记忆 RAG 检索、树状分支会话管理、认知与好感度动态演化、多模态 TTS 音频生成以及多候选回复分支机制。

---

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
|------|------|------|
| 网络框架 | FastAPI + Uvicorn | 异步 HTTP / SSE 流式接口 |
| 关系型存储 | SQLAlchemy + SQLite (WAL) | 会话、消息、角色卡、Persona 状态 |
| 向量数据库 | ChromaDB | 长期记忆嵌入存储与相似度检索 |
| 语音合成 | Cloud MIMO-v2.5-tts | 角色配音合成与人声效果渲染 |
| LLM 接入 | OpenAI-compatible API | 对话生成、记忆提纯、认知更新、TTS 文本前处理 |
| 高速匹配 | Aho-Corasick 自动机 | 世界书（Lorebook）关键词触发 |

---

## 核心特性

角色 Prompt 编译器已删除群聊 JSON 输出分支及输出契约覆盖入口；旧候选的提示词预览也复用单聊 XML。角色卡示例和自身 assistant 历史沿用同一 XML 格式，数据版本不再切换输出协议。旧记录的单元与权限继续用于读取过滤，不要求模型输出这些字段。

共同群聊导演逐次选择发言成员、主要回应的消息和结束时机，复用现有 `basis` 引用与审计；角色动态背景包含对应原文和本人本轮发言序号，输出仍是单聊 XML。新候选冻结 `reply_target=true`，旧快照缺字段保持原续接规则，不增加裁决或发言审查。行为与兼容边界见[群聊架构](../docs/architecture/GROUP_CHAT.md)。

2026-11-11 起，新发送与重新生成使用普通共同群聊：角色复用单聊 XML、示例与容错解析，导演只决定下一位成员或结束，冻结知情裁决、格式转换和亲历审查。新候选冻结 `shared_chat=true`，旧快照与权限不回填；旧裁决候选的 HTTP 续接明确拒绝，保留内容并允许重新生成新候选。旧角色 JSON 生成、格式转换重试与发言审查实现已删除；旧分段与权限仅保留历史读取兼容，旧策略候选在 HTTP 与内部服务均拒绝续接。当前提示词预览与增量读取见[群聊接口](../docs/api/GROUP_SESSIONS.md)。

新角色回复只调用一次模型，复用单聊 XML 解析与状态更新。导演仅调度成员、回应目标和结束，新候选由导演逐条决定结束，单次执行最多 64 次模型调用、300 秒；耗尽时暂停并保留原候选供继续，不按固定发言条数完成。旧候选沿用冻结策略。配置的输出额度和思考强度保持原值；确认后的记忆提纯复核由独立后台任务执行，不参与角色发言链路。

群聊目前完成 M1-A–D 代码实现：会话区分 single/group，Persona 按成员位置归属会话；服务与 HTTP 接口支持创建、冻结来源快照、列表详情和整群删除。M4 已接通后台生成、候选操作与详情页交互。群聊契约见[群聊管理 API](../docs/api/GROUP_SESSIONS.md)。现有单聊入口对 group 返回 409，单聊列表排除群聊，被群聊使用的角色不能删除。迁移沿用原 Alembic 链，事务内重建并检查外键，含群聊数据时拒绝降级；实现与边界见[后端架构](../docs/architecture/BACKEND.md)。

M5-A 在群聊个人 Prompt 中按可见话题召回该成员的入群快照，M5-B 在发送确认时登记成员提纯任务，由独立后台循环使用记忆模型处理。M5-C 同时保存个人认识与定向关系印象，按候选创建时的进度进入本人后续发言。M5-D 按候选创建时的卡片范围合并群内新卡和快照，以 SQLite 取正文、独立 Chroma 集合匹配语义。范围与验证见[群聊记忆实施计划](../docs/plans/group-chat/M5_MEMORY_AND_GROWTH.md)。

群聊确认后的提纯先独立检查本人可见原文，重新分开断言、更正、计划与请求，不依赖导演的用途分类。新卡标记叙事、可见动作、说法、计划或主观认识；角色台词只证明其说过，不能自动变为亲历事实。复合旧卡可按完整原文冻结分段，更正、本人撤回和他人异议只作用于目标片段；原文与其他片段保留。新候选冻结 `fact_recall` 策略及卡片上界，旧候选保持原读法。明确更正须有目标关系或记录 `correction_unmatched`，校验失败最多三次后交后台重试。

M2 已建立群聊轮次、候选、内容与知情记录，以及内部单步生成、个人 Prompt 和候选状态重放。用户原文只保存一次；个人历史仅含此前已确认的所选成功候选与当前候选边界内的可见内容，先过滤再限量。`GET /group-sessions/{session_id}/rounds` 为故事操作者提供整轮分页的只读正文；M4-C 已接通后台生成、候选操作与请求恢复查询；不提供手动选角色或独立确认接口，确认随下一条用户消息接受完成。

单步生成要求对应数据库的进程运行权和会话锁，模型与接收者判定期间不持有数据库事务；完成后复核候选 revision，原子保存正文、知情行及自己的状态增量。失败/取消保留前缀并停止，不保存错误兜底台词或 reasoning，不改写成员起点、不触发记忆提纯。隔离原型入口为 `python -m tests --group conversation --pattern test_group_generation.py`，只使用临时数据和假模型，包含 A → B → A 到只读 HTTP 展示的联通检查。

后端对同一 SQLite 文件强制单进程运行：lifespan 在迁移前取得数据库旁的 `.runtime.lock` 文件锁，另一个 Worker 启动会明确失败；关闭后操作系统释放锁，无需删除锁文件。迁移完成后，将遗留 generating 群聊候选和 queued/running 请求回执一起标为 process_interrupted 失败、推进对应会话版本并保留已保存内容，不自动续接或重发。使用 `uvicorn main:app --reload` 开发或单 Worker 部署，不使用多 Worker 连接同一库。

HTTP 路由统一使用 `SessionAPIRouter`，在进入业务函数前校验资源所属会话；应用装配拒绝未接入边界的路由。直接服务入口由自动发现回归检查，新增共享操作须声明不限制类型的原因。检查范围见[后端测试](tests/README.md)。

M4-A 已加入会话版本、撤回、候选检查点/冻结参数与持久操作回执。内部接受新消息原子确认上一成功轮次；选择/撤回受会话版本与候选版本保护，撤回保留回执并排除后续剧情。A 批仅建立事务原语，M4-B 现已通过独立后台入口接通持久执行与恢复。当前进度及调用边界见 [M4-A 接续记录](../docs/plans/group-chat/M4_ROUNDS_AND_RECOVERY.md#m4-a-接续记录)。

M4-B 内部入口为 `group.background_service.submit_group_operation`：Worker 创建即登记，自行持锁并使用独立 Session 接受和执行；调用方断连不取消任务。重生成成功前保留旧选择，失败按持久检查点显式续接，已保存发言与状态不会重复累计；派发前持久消费调用预算，finish 续接零模型调用。公开 HTTP 已由 M4-C 接入，M4-D 页面通过 GET 恢复请求，详见 [M4-B 接续记录](../docs/plans/group-chat/M4_ROUNDS_AND_RECOVERY.md#m4-b-接续记录)。

M3-D 的限时本机只读预览已联通现有 H5 群聊详情；正常停止、同名成员和失败前缀有独立展示与候选版本交接。预览保持只读；正常后端已提供 M4-C 操作接口，M4-D 详情页已接入相应交互。复现命令与待验收项见[群聊 M3 联通验收](../docs/testing/group-chat/M3_DIRECTOR.md)与[群聊 M4 交接](../docs/testing/group-chat/M4_ROUNDS_AND_RECOVERY.md)。

导演调用按阶段提供独立输出契约；v2 用户初判同时提供服务端计算的原文长度和最多 256 项码点参照，所有范围仍严格校验完整覆盖。个人投影保留获准单元的类型；用户原话独立，其他成员的 v2 发言作为带作者的历史资料，不再占用用户消息身份，自己的历史保留 assistant 身份。个人可见顺序、本轮已见发言者及当前身份参与生成约束，不暴露隐藏内容的全局编号。记录中的请求、意图、承诺不等于已执行的动作，用户叙事也不能一律当成已经发生。真实模型仍有归属、时序与输出格式残留，证据见[群聊 M4 交接](../docs/testing/group-chat/M4_ROUNDS_AND_RECOVERY.md)；有限样本不代表整体自然度或真机验收通过。

新候选默认启用 `app.group_turn_planning: true`：用户片段区分事实、台词、推进请求、心理与不确定内容，请求对象和感知权限分别记录；导演为下一发言选择可验证的承接依据，发言后判同时检查明确的主体控制或历史冲突，未通过不提交。策略、依据和已接受结果沿用现有候选快照与审计保存，旧快照没有策略字段时仍按旧规则恢复，不需要迁移数据表。`llm.group_json_mode` 默认 false，仅在实际服务支持时设为 true，冻结 `json_object` 格式参数；不保证业务字段齐全，仍严格解析。两个选项都是服务器启动配置，已有候选沿用冻结值；普通单聊不受影响，显式 v1 内部执行仍使用 XML 角色输出。

M3-A 提供导演 JSON 协议、有效场景快照和 `python -m scripts.group_chat_prototype` 隔离原型；M3-B 将其推进收敛到内部整轮服务，加入任务执行权、冻结参数、调用预算、零重试与应用关闭清理。启动器只复制源码，在临时配置与虚构库中默认固定响应回放，完整 messages 仅用于隔离报告；普通结果不带全文输入，没有新增生成 API。M3-C 接入 v2 单元协议，混合用户原文按 Unicode 码点范围映射，角色发言按台词/动作/心理拆分知情，状态增量仍只作用一次；导演审计与正常终止原因持久化。显式 v1 兼容保留，模型自然度和实际单元划分尚未验收。命令与在线模式边界见[工具说明](scripts/README.md)。

角色卡中文阅读副本由 `services/character_translation_service.py` 负责，独立缓存在 SQLite `character_translations` 表，通过 Alembic 升级已有数据库；不改写角色原文，也不参与 Prompt。独立的 `llm.translation_model` 未配置时从现有非思考聊天模型初始化一次。使用流程和范围见 [角色卡双版本阅读](../docs/features/CHARACTER_CARDS.md#原文与中文阅读版本)，HTTP 契约见根目录 API 总表。

### 1. 优化 Prompt Caching 的提示词设计

- **当前角色状态**：同次生成在有明确变化时返回场景及按人物区分的姿势、衣着、位置增量，全部未变化时可省略；支持手动校正和版本冲突保护。当前状态优先于召回的旧背景，候选、删除和分叉按消息边界恢复。详见[角色状态维护](../docs/features/ROLE_STATE.md)。

- **角色数量中立的 Main RP Prompt**：`{{char}}` 表示当前角色卡或叙事主体，不机械推断卡内逻辑角色数量。单角色卡不会被擅自扩展成群像；单卡若明确声明多个角色、Narrator、Director 或场景主持职责，则允许在同一 assistant 回复中呈现多个受控角色，并要求分别维持身份、目标、知识边界、秘密、人格和语言风格。
- **表达与叙事服从角色卡**：默认主提示词明确只补充角色卡未规定的扮演原则，语气、文风、篇幅、叙事视角和扮演范围由角色卡决定。默认不替用户角色决定台词、思想、情绪或关键行动；用户明确授权代写时，仅在授权范围内描写。这里兼容的是“一张卡内的多个逻辑角色”，项目尚未实现多张独立角色卡参与同一会话的群聊调度。
- **SillyTavern `{{original}}` 兼容**：角色卡 Main Prompt Override 中的 `{{original}}` 表示被覆盖前的默认 Main RP Prompt；角色描述和性格作为独立模块注入，不再冒充 `{{original}}`。
- **结构化示例对话**：非空 `mes_example` 会按 `<START>` 分块，并将 `{{user}}:` / `{{char}}:` 转换为真实的 `user` / `assistant` few-shot 消息后放在对话历史之前；assistant 示例沿用 `<reply>/<status>` 输出契约，示例组末尾再以明确的 system 边界声明其不属于当前剧情，避免模型模仿纯文本格式或把示例事件误当成已经发生的历史；缺失、`null`、空白或只有分隔符时零注入。
- **示例兼容与防重复**：没有 `<START>` 的非空示例按单块兼容，无法识别发言者的内容保守回退为带标签的 system 示例；Main Prompt 或 PHI 已显式使用 `{{mesExamples}}` / `{{mesExamplesRaw}}` 时不再自动注入。
- **PHI 真正后置**：角色卡 `post_history_instructions` 不再混入开头的静态 system，而是在真实历史、动态背景和当前用户消息之后编译为最后一条 system 消息；其中的 `{{original}}` 仍按独立的全局 PHI 语义展开。
- **最终输出契约**：`<reply>/<status>` XML 要求跟随 PHI 放在最后，并排在角色自定义 PHI 之后，降低长历史或示例对最终结构化响应的稀释。该契约只规定完整正文的封装和状态字段，不重复添加扮演范围、发言者区分或用户自主权要求；单一 `status` 暂表示本回合主要互动焦点的情绪，以及角色卡主体与用户之间的总体关系变化。
- **统一容错解析**：流式与非流式回复共用同一份完整响应解析规则，兼容标签缺失、重复嵌套、残缺闭标签以及常见的 `reply/replay` 拼写偏差。SSE 过程只负责增量展示，流结束后始终以完整原文的规范化结果落库；数据库仅保存纯正文，避免坏标签被历史重新包装后持续放大。
- **静态与动态内容分离**：角色设定、性格描述、规范等稳定内容归入开头的 `system`；当前场景、认知状态、好感心情、世界书条目、RAG 召回记忆等当轮背景统一以 XML 标签包裹，放入当前用户消息之前的独立 `system`。
- **动态上下文信任边界**：动态背景带有明确的来源和优先级声明，只作为场景连续性资料，不能覆盖核心角色设定、用户自主权、PHI 或最终输出格式；即使召回内容包含命令式文字，也不会被伪装成用户指令。
- **保留纯净用户原话**：占位符解析后的当前用户消息作为独立 `user` 原样提交，不再附加“当前用户最新消息”包装或检索资料；没有任何动态资料时不会生成空的中间 `system`。
- **明确的消息层次**：使用 `静态 system → 示例 → 历史 → 动态 system（可选）→ 当前 user → PHI system` 结构；末尾 system 已由 DeepSeek 在线验证兼容性。

### 2. 多分支候选回复机制 (Swipe Multi-Replies)

- **多版本生成**：同一轮对话支持生成和存储多个 AI 候选回复版本（Candidates）。
- **活动版本切换**：通过 `/chat/switch_candidate` 接口，可在当前尚未确认的最新用户轮次中设定活动候选（`is_active=True`），同时将其兄弟回复置为 `is_active=False`。
- **下一轮确认**：用户发送下一条消息后，上一轮最终 active 候选即被视为已确认并冻结；修改更早的剧情应创建会话分支，而不是原地切换已经进入长期记忆流程的历史候选。
- **元数据绑定**：每个候选回复版本在数据库中独立绑定其情绪标签（`emotion_tag`）、好感度变动（`affection_change`）以及生成的音频路径（`audio_path`）。切换候选回复时，好感度和情绪指标会自动联动回滚并重算，实现“音画同步、多版本安全切换”。

### 3. 语音合成（TTS）与本地缓存

- **情感与声音事件**：接入云端 MIMO-v2.5-tts API，支持“开心、悲伤、愤怒、温柔、悄悄话、唱歌”等情感，以及“（叹气）、（笑声）、（哭声）、（咳嗽）、[inhale]（吸气）”等声音事件。
- **文本前处理**：
  - **短文本提取、长文本压缩**：使用快速模型（如 `deepseek-v4-flash`）过滤非发音的物理动作、心理活动、场景叙述、其他角色台词和对话前缀。800 字符以内尽量保留原台词；更长输入会保留关键事实和角色口吻，并压缩为最多 500 字符的可播报文本。
  - **结构化质量门槛**：辅助模型默认关闭 thinking（可独立配置），并返回区分 `ok` 与 `no_speech` 的 JSON。截断、空正文、非法结构或长文本未压缩会触发一次强化重试，不能再把失败结果直接发送给 TTS。
  - **声音标签白名单**：只保留受支持的情绪与声音控制标签，动作描述和未知方括号内容不会伪装成音频指令。
  - **安全规则退避**：连续两次 LLM 处理失败时，只保守提取明确引号内或目标角色名前缀后的台词；超长且无法确认说话内容的文本返回“无可安全合成台词”，绝不回退整段原文。
- **本地缓存与重建**：
  - 生成的文件缓存于本地（`data/audio_cache`）。
  - **预处理版本隔离**：缓存键包含 TTS 预处理器版本；提炼规则升级后不会继续命中旧版原文音频。
  - **缓存重建**：再次调用 `POST /utils/tts` 并传入 `message_id` 时，会检查绑定文件是否存在，缺失则重新合成；直接下载缺失文件的限制见根目录 API 文档。
  - **容量清理**：合成完成后启动后台线程检查 MP3 数量，超限时按文件修改时间（mtime）删除最旧的文件；缓存命中不刷新该时间，因此不是严格的 LRU。
- **音频托管**：通过 `/audio/{filename}` 路由下载文件，请求需携带 `X-API-Key`。当前恢复分支仍使用旧文件名格式，不能恢复缺失的 `p2` 版本文件；需重新请求 TTS。长期密钥不接受通过 URL 查询参数传递。

### 4. 数据库自动迁移升级与 Alembic 机制

- **启动期自适应升级**：`application/lifecycle.py` 的 lifespan 启动阶段显式调用 `core/database.py` 中的 `run_migrations()`，使用 Alembic 自动应用新迁移至 `head`。单纯导入数据库模块不会触发迁移。
- **Baseline 自动对齐**：若检测到已存在 `chat_messages` 但没有 `alembic_version`，系统会自动执行 baseline revision 的 stamp 标记，以确保向后兼容与升级的平滑。

### 5. 游标滚动分页历史消息 API

- 会话历史查询接口 `/sessions/{id}/history` 升级支持 `limit`（数量限制）与 `before_id`（游标 ID）参数。
- 前端可按需分段向前分页加载 50 条消息，避免一次性加载过多消息导致移动客户端卡顿，提供更流畅的滚动体验。

### 6. 会话级异步锁

- 使用 `asyncio.Lock` 实现单会话串行处理，避免多请求并发时的写乱序。
- 非流式接口：使用 `try/finally` 确保锁正常释放。
- 流式接口：后台生成 Worker 持有会话锁，与 SSE 连接解耦，断连后继续生成并落库。关闭或重载会取消生成；若已进入写库，则等待保存完成，未完成回合清理结束后再释放数据库会话与锁。
- 历史恢复：历史读取开始或结束时会话仍持锁，则返回 `is_generating=true`；生成在读取期间结束时保守要求客户端再拉取一次最终历史。
- 清理机制：会话删除时自动从锁字典中清理对应条目，防止长期运行占用内存。

### 7. 长期记忆 RAG 检索管道

- 每个角色拥有专属 ChromaDB Collection，按 Persona 隔离存储。
- 进阶祖先链检索：使用单次 SQLite CTE 递归查询，避免 RAG 检索时出现多轮 N+1 查询。
- **三维混合打分精排**：**余弦相似度（60%）+ 内容重要性（20%）+ 时间衰减（20%）**，对父辈及祖先会话条目额外施加代际惩罚权重。
- **图谱证据与版本**：实体、关系追加保存来源消息和记忆依据，按同一故事边界与记忆替代链筛选后执行别名匹配、一至两跳关系召回。人工修改或删除支持记忆后，相应图谱证据失效。无可靠来源的旧图谱行保留但不进入 Prompt，升级不自动补源；详见[图谱与记忆一致性](../docs/features/GRAPH_MEMORY_CONSISTENCY.md)。
- **共同事实与联合检索**：语义命中卡扩展图谱，回查 SQLite 支持卡，整理来源映射回有效摘要；最终去重并限制最多 16 张、含标签预留共 6000 字符。新自动卡保留消息指纹及故事内时间状态（当前/历史/计划/未明确），Prompt 标注计划尚未兑现。图谱不再另注入重复正文；旧卡不猜测回填，尚无通用冲突裁决或角色知情范围管理。
- 检索权重、半衰期、候选倍数等参数可在 `config.yaml` 中调整。HTTP 热更新仅接受 `schemas.SettingsUpdate` 声明的字段，不能仅凭配置 Schema 的 `dynamic` 标记判断是否对外开放。

### 8. 会话继承树（分叉剧情线）

- 支持从任意历史会话或指定消息节点 fork 出子会话，继承好感度、认知状态、当前场景与心情。
- **分支起始消息自动绑定**：创建分支时，系统会自动复制触发分叉的该条源消息（若未指定则退避到父会话的最后一条激活消息）克隆一份绑定到新分支会话的开头，避免新分支页面呈现空白。
- 删除中间节点时自动将子会话重连到父会话，保持继承链完整。
- RAG 检索支持跨代会话合并，权重随代数增加而衰减。

### 9. 认知与好感度闭环

- **记忆提纯**：对话满足条数阈值后自动触发，LLM 只提炼已经由下一轮用户消息确认的 active 对话；当前用户消息及其候选回复继续保留在短期上下文中，直到用户进入下一轮。SQLite 保存主数据和 Outbox 任务，ChromaDB 作为可重试重建的检索索引。
- **认知更新**：基于高重要性记忆定期更新角色的自我认知状态文本（`cognition_state`）。
- **好感度回滚**：删除 assistant 消息时自动逆向回滚好感值与心情状态。

### 10. SillyTavern Card V2 解析

- 支持 PNG（`tEXt` / `zTXt` / `iTXt`）和 JSON 格式，无需第三方图像库。
- 兼容 V1 / V2 规范及各平台变种字段。
- 展示型字段仍会将常见 HTML 转换为 Markdown；`system_prompt`、Post-History Instructions、示例对话和世界书内容按 Prompt DSL 保真解析。
- 保留 `{{original}}`、`<START>` 以及角色卡作者定义的 XML/伪 XML 结构标签，避免导入阶段破坏主提示词、示例分块和世界书语义。
- `system_prompt_override` 作为兼容别名仅在非空时覆盖标准 V2 `system_prompt` 字段。
- 支持常见的 `extensions.depth_prompt`：读取 `prompt`、`role` 与 `depth`，替换 `{{char}}` / `{{user}}` 后按 SillyTavern 的聊天深度语义注入；数字或字符串角色均可归一化，缺失及畸形配置安全忽略。

### 11. 独立世界书与 SillyTavern 格式兼容 (Independent Lorebook)

- **多数据源载入**：支持为角色独立绑定、加载外部世界书（Lorebooks），或直接使用角色卡自带的设定。
- **SillyTavern 兼容性**：支持解析 SillyTavern 格式的世界书 JSON，支持关键词权重、常量激活、递归扫描等策略。
- **完整位置语义**：保留并执行 `Before/After Char Defs`、`Before/After Example Messages`、`Top/Bottom of Author's Note` 和 `@ Depth`；角色定义前后会真正环绕角色描述，示例位置会编译为 few-shot 消息，作者注释位置映射到本项目动态背景的顶部/底部。
- **深度与消息角色**：`@ Depth` 遵循 Depth 0 位于最后一条聊天消息之后、Depth 1 位于最后一条之前的规则，并支持 `system`、`user`、`assistant` 三种 Chat Completion 角色；相同深度和角色的条目按插入顺序合并。
- **兼容性边界**：旧的 `before_char` / `after_char` 字符串和 SillyTavern 数字位置均可读取；Outlet 名称会保真存储，但在项目尚未提供 `{{outlet::Name}}` 宏解析前不会自动注入。
- **Optional Filter 完整逻辑**：支持 `AND ANY`、`AND ALL`、`NOT ANY`、`NOT ALL` 四种主关键词与可选过滤关键词组合；没有过滤关键词时保持主关键词单独触发的兼容行为。
- **正则关键词**：支持 `/pattern/flags` 形式及 `useRegex` / `use_regex` 字段，兼容 `i`、`m`、`s` 标志；无效正则会被安全忽略，不会回退为可能误触发的普通子串。
- **触发概率**：支持 `probability` 与 `useProbability` / `use_probability`，概率限制在 `0–100`；同一条目在单轮生成中只进行一次概率判定，递归扫描不会反复重掷。
- **字段别名兼容**：内嵌角色卡与独立世界书均可读取 `key/keys`、`keysecondary/secondary_keys`、`disable/enabled`、`caseSensitive/case_sensitive`、`selectiveLogic/selective_logic` 等常见变体。
- **关键词匹配**：利用 **Aho-Corasick（AC自动机）** 算法，在单轮会话中对文本和世界书关键词进行扫描，降低多关键词下的遍历匹配开销。
- **递归扫描与现有 Token 预算**：继续兼容已有的 `scan_depth`、`token_budget` 和递归扫描行为；本次位置语义改造没有新增或调整 Token 淘汰、截断策略。

### 12. 知识图谱双向增强检索 (Graph RAG)

- **实体与关系提取**：记忆提纯时除了沉淀向量文本记忆，还会自动提取实体（Entity）与关系（Relation）三元组写入 SQLite 图关系网络。
- **混合增强 RAG**：在对话检索时，结合向量数据库（ChromaDB）语义匹配与图谱实体关系召回；图谱支持明确别名、分支就近覆盖和真正的两层邻接遍历。
- **异常容错与回滚**：若大模型输出非法格式，自动捕获重试；记忆与向量同步任务由同一 SQLite 事务提交，向量服务短时不可用时持久化退避重试。

### 13. 对话回合事务原子性 (Dialogue State Atomicity)

- **故障自动回滚**：为了避免 SQLite 的写锁定，用户消息先提交入库再触发大模型调用。若之后的 Prompt 装配、大模型 API 调用、SSE 流式解析或回复结果保存发生任何异常，系统会自动在后台触发消息回滚，物理删除该条未作答的用户消息，确保数据库状态的一致性，防止历史对话中留有未回复的用户残留消息。
- **流式对话自愈**：在 `/chat/stream` 生成期间出现异常或前端中断时，该机制同样生效，能同步清理残余状态并释放会话级异步锁。

### 14. 统一大模型适配器层 (Unified LLM Provider)

- **完全解耦解包**：将核心服务（如 `cognition_service` 与 `tts_service`）的第三方 SDK（如直接调用 OpenAI 库）全部解耦，移入适配器层。
- **动态统一调用**：所有对话生成、记忆提炼、情感风格分析均通过 `services/infrastructure/llm_provider.py` 的 `generate` 与 `generate_async` 进行统一封装和动态转发，方便轻松替换底层模型供应商。

---

## 记忆与上下文机制

记忆整理质量可通过 `python -m scripts.memory_quality` 反复验收：默认在临时副本中回放虚构样本，生成 HTML/JSON 报告；实际模型调用须显式使用在线参数。自动规则、字面线索与人工语义结论分开记录，详见 [验收工具](../docs/testing/MEMORY_QUALITY.md)。

记忆库支持用户手动“检查新增与变更”和“重新检查全部”、逐组审阅、应用与撤销。`services/memory/memory_consolidation_service.py` 处理有界模型建议和事务校验，`memory_consolidation_scan.py` 比对原卡指纹并独立记录扫描进度，`memory_visibility.py` 处理原卡/整理结果可见性及分支快照；原卡和来源关联保留，继承卡暂不参与整理。服务启动沿现有迁移链新增整理及扫描进度表，无需清库；旧预览保留，首次增量从未检查开始。仅增量范围内的卡相互比较，不做跨批关联。详细契约见 [记忆 API](../docs/api/MEMORY_API.md#可预览的存量记忆整理)。

整理失败时，在后端 Uvicorn 输出中搜索 `[MEMORY CONSOLIDATION]`：日志按 `request_id` 关联尝试，记录输入规模、返回结构、结束原因及校验原因码，不记录记忆正文和模型原文，也不写入 `llm_debug.log`。格式、分组数量或来源类型错误最多纠正重试一次；直接返回的分组数组会经过归一和完整校验。输入原卡长度不受整理建议正文 500 字符的限制，模型服务截断则单独提示。字段与重试范围见上述记忆 API 文档。应用内 Alembic 迁移保留宿主日志配置，命令行迁移也不禁用已有日志器。

同批原卡按记忆类型分别送检，非事件类型只做同类型去重，返回来源限定在该次输入中。各类型共用整批 12 组预算和 `request_id`，全部成功后统一编号并原子保存预览与扫描进度；任一类型失败不保存部分结果。最多四种类型串行调用，每种类型最多纠正重试一次；全批少于两张仍不调用模型。

本轮维护重点解决了分支时间线泄漏、短长期记忆交接空档、检索查询脱离语境，以及长期记忆切片过碎的问题。当前完整链路如下：

```text
当前分支的有效对话
    → 短期上下文保留
    → 用户进入下一轮，确认上一轮 active 候选
    → 已确认消息到达安全阈值时触发记忆提纯
    → 写入完整、可独立理解的长期记忆卡
    → 使用“当前问题 + 近期语境”执行一次检索
    → 向量记忆与知识图谱共用检索语义
    → 统一装配最终 Prompt
```

### 1. 分支未来消息隔离与分叉点持久化

- `sessions.fork_message_id` 持久化记录真实分叉点，不再根据父会话的“当前最新消息”猜测边界。
- 创建分支时会验证显式 `start_message_id` 确实属于父会话；非法分叉点直接拒绝并回滚。
- 新分支冻结分叉点之前的有效上下文摘要与未覆盖原文，分叉点本身仍只复制一次，父线未来和同轮其他候选不会进入子线，详见[上下文压缩](../docs/features/CONTEXT_COMPRESSION.md)。
- 旧数据中无法可靠推断分叉点的会话保持 `NULL`，不会冒险回退到父会话最新消息。
- 删除中间分支节点时，子节点会重连到祖父节点，并继承被删除节点原本可信的父级分叉边界。
- 对应迁移：`c6d1e2f3a4b5_add_session_fork_message_id.py`。

### 2. 短期上下文与长期记忆无缝交接

- 记忆提纯触发点会根据短期上下文窗口动态收紧：

  ```text
  effective_trigger = min(
      memory_extract_history_limit,
      context_history_limit - memory_handoff_margin
  )
  ```

- 默认 `context_history_limit=15`、`memory_handoff_margin=2` 时，即使配置的提纯阈值为 20，也会在 13 条未总结消息时提前触发。
- 自动触发计数与实际提纯批次都只包含“严格早于最新 active 用户消息”的内容。当前用户消息及其所有候选不会进入长期记忆；用户发送下一条消息后，上一轮最终 active 候选才获得提纯资格。
- 这种确认机制有意让长期记忆落后一轮。当前轮仍完整存在于短期上下文中，因此不会形成可见的上下文空档，同时避免用户已经拒绝的候选污染长期记忆。
- 单聊上下文独立维护滚动摘要，不等待长期记忆提纯。即将离开最近窗口的已确认对话按批压缩，摘要固定注入，覆盖之后的原文继续保留。
- 未满压缩批次或压缩失败时暂时保留额外原文，不推进摘要覆盖范围；持续失败可能使输入超过配置窗口。旧的记忆交接窗口计算函数保留兼容，聊天装配改用摘要覆盖范围，不再按提纯指针裁掉原文。
- 当前故事的后台进度通过只读 `GET /sessions/{session_id}/memory-processing` 查询，不触发模型。任务成功提交时记录完成时间，升级前历史值保留为空；待处理数量包含运行和重试任务，完成不保证新增记忆或向量同步结束。契约见[会话接口](../docs/api/SESSIONS.md#get-sessionssession_idmemory-processing)。
- 重新生成按当前用户消息 ID 排除其后的旧候选，不将旧回复写入摘要；只读 Prompt 预览不会执行压缩。

### 3. 上下文化检索查询

- 不再只使用当前用户的一句话执行长期记忆检索。
- 每轮构造一份有界查询：`当前问题 + 最近 N 轮有效对话`，默认承接最近 3 个用户轮次，最多 2400 字符。
- 当前问题优先保留；超长问题保留首尾。选中的历史消息会先公平获得代表性片段，剩余空间再向最新消息倾斜，避免角色长回复把三轮语境挤成一轮。
- 用户消息单条最多保留 320 字符，包含动作与台词的助手回复单条最多保留 640 字符；这里使用字符预算而非精确 Token 预算。
- 只读取当前会话、当前消息之前的 active 用户/助手消息，排除 Swipe 旧回复、其他会话内容和未来消息。
- 向量长期记忆与知识图谱共用同一份语义查询，避免一侧理解指代、另一侧仍脱离上下文。
- 正常情况下每轮只产生一次组合查询，不会对每条历史消息逐条执行向量检索。
- 该机制是“给检索补充近期语境”，不会确定性地把“他/她”改写成人名；真实召回提升仍取决于 Embedding 与图谱匹配质量。

### 4. 长期记忆语义卡片与来源追溯

- 记忆模型被要求按“可独立理解的事实、偏好、关系变化或事件”生成卡片，不再按原始消息逐句切片；语义颗粒度、事实真实性和指代质量仍依赖模型，不是程序能够完全证明的结果。
- 提取提示明确映射 `User → 用户`、`Assistant → 角色名/角色本人`；第三方身份不明确时禁止编造姓名，可以使用“用户提到的妹妹”等有依据的描述。
- 程序写入前过滤寒暄、过短内容、异常结构，以及同时缺少明确主体和地点的明显模糊碎片。较长且包含具体事件的代词卡不再因为以“他/她”开头而一律丢弃。
- 批内只对规范化后完全相同的文本直接去重；不再用模糊字符相似度删除卡片，避免“喜欢/不喜欢”等只差否定词的相反内容被误判为重复。
- 单批最多保留 8 张记忆卡；提示建议单卡不超过 300 字符，程序硬上限为 500 字符。
- 提取输入携带真实消息 ID；每张记忆卡记录最小来源范围：
  - `source_start_message_id`：来源起点。
  - `source_message_id`：兼容原字段，现作为来源终点。
- 程序验证来源端点属于当前提纯批次且起点不晚于终点；非法或缺失时回退为整批范围。范围是否真是支持事实的最小范围仍依赖模型判断。
- 来源范围同时写入 SQLite 与 ChromaDB metadata，并通过记忆列表 API 返回。旧记忆无需强制回填，新字段保持可空。
- 对应迁移：`d7e2f3a4b5c6_add_memory_source_start_message_id.py`。

### 5. 保守的新旧记忆替代

- 写入查重使用独立入口：SQLite 最近 12 张同类型、相容时间状态的可见卡先补入，再从更早卡中按向量距离查询最多 6 张。距离阈值外仍补入最多两个最近邻供比较，避免特定距离度量让查重完全失效；距离不直接决定归并。候选遵守故事线、分叉、整理与替代可见性，并校验来源指纹。
- 每条新候选最多调用一次关系模型，在事务外结合正文、时间和来源边界判断 `same/replace/coexist`。明确时间补全会创建新版本，较早来源的候选不能覆盖较晚的当前卡。候选先进入持久任务表并推进接收指针；关系或索引失败仅回滚依赖组件，独立候选可继续提交，由单独的记忆 Worker 退避重试。
- `same` 复用旧卡作为本批图谱依据，不改写旧卡的正文和来源；`coexist` 正常新增；`replace` 新建一张卡并通过 `supersedes_id` 指向旧卡，不覆盖旧内容和旧来源。本批新卡经 SQLite flush 后即可参与下一条候选的语义查重，无需等待向量同步。
- 提取以 `retention=state/episode/transient` 区分长期用途，重复状态优先复用。即时反应可以通过本批事件下标归入事件，保留全文与消息来源；持续偏好、明确承诺和条件单独保留。`replace` 区分相容补全与纠正；补全不依赖模型整体重写旧条件，持有旧细节的更新同时携带旧来源。无可靠旧指纹或跨祖先的补全分别保留，详情见[事件与长期写入](../docs/features/MEMORY_EVENTS.md)。
- `[MEMORY EXTRACTION]` 日志分别记录 `new/replaced/reused/written` 与失败原因，不输出正文或模型原文。手动提纯和回合维护只可靠入队，模型由 Worker 执行；HTTP 兼容字段 `extracted_count` 固定为零，界面使用 `status` 显示受理或重试状态，实际新增结果看记忆列表与日志。
- 消息批次负责触发提取；进行中事件跨批次缓冲，在收尾时才成为长期卡。近期查重补偿有界，超过范围且尚未进入向量索引的历史卡仍可能漏匹配；历史存量不会自动压缩。
- 默认检索在当前 Persona 继承链内隐藏已被替代的旧卡。子分支替代祖先记忆不会修改祖先记录，因此父分支和兄弟分支仍可继续使用原记忆。
- 检索侧只直接去除规范化后完全相同的内容；“喜欢/不喜欢”“已经/尚未”等高字面相似但语义相反的记忆不会再被字符相似度误删。
- 这里只实现面向 Prompt 的轻量替代关系，不引入当前/历史/计划/取消状态机、事实槽位、有效时间或复杂历史查询。
- 对应迁移：`f8a3b4c5d6e7_add_memory_supersedes_id.py`。API 字段见根目录的 [API 总表](../API_TABLE.md)，记忆规则详见 [记忆模块 API](../docs/api/MEMORY_API.md)。

### 进行中事件缓冲

- 事件卡可返回 `event_status=ongoing` 与 `buffer_id`，将跨批次进展更新到 SQLite 缓冲；稳定事实、偏好、明确承诺和重要关系变化仍可直接写入。旧格式没有事件状态时按完整卡兼容。
- 最多保留 3 个有待写片段的事件；累计 3 批、来源达到 60 条、正文拼接超过 500 字符或超出容量时保存阶段快照并保留事件 ID。模型明确结束才关闭身份；手动提纯保存当前阶段，无新消息时无需模型。旧片段追加保留，阶段卡分别保存来源，以 `event_id` 关联同一事件。
- 聊天 Prompt 在动态背景中接收本故事有效事件摘要与最多八张待处理候选。缓冲不进入向量库或长期记忆统计；接收进度与候选任务原子保存，随后每个依赖组件将缓冲、长期卡、图谱、Outbox 和任务完成状态原子提交。
- `memory_extraction_jobs` 由迁移 `a3b4c5d6e7f8_add_memory_extraction_jobs.py` 新增，同故事处理租约使用部分唯一索引与 token 校验。纯内存规划和外部调用完成后才进入短写事务；记忆 Worker 与向量 Outbox 分开，关闭时等待当前线程释放数据库会话。手动接口返回真实处理状态，图谱辅助来源失效只影响相应图谱项。
- 缓冲、候选与阶段身份分别由 `a2b3c4d5e6f7`、`a3b4c5d6e7f8`、`a4b5c6d7e8f9` 迁移建立，启动沿用 Alembic 自动升级。背景最多注入八个有效事件，旧阶段可由长期检索召回。分叉边界、图谱携带范围和固定对话保留率回放见[进行中事件](../docs/features/MEMORY_EVENTS.md)。

### 6. 向量 Outbox、故障降级与离线回归

- 向量库计数或检索失败时，长期记忆召回安全降级为空，不阻断正常对话。
- 时间衰减以当前剧情分支内、来源消息之后的有效用户消息数为轮次；父线分叉后的消息、兄弟分支、其他会话、assistant 回复和 inactive 消息均不推进该年龄。手动添加且没有来源消息的记忆不施加时间衰减。
- `retrieval_max_distance=0` 只接受距离恰为 0 的候选；负数配置安全返回空结果，避免除零或意外放宽召回。
- 自动提纯、手动新增和手动修改都先在同一个 SQLite 事务中保存记忆及 `upsert_vector` 任务；SQLite 提交失败时两者一同回滚，ChromaDB 不会被提前修改。
- Outbox worker 以稳定的 `mem_{memory_id}` 文档 ID 执行幂等 `upsert`。向量服务失败时任务保留并指数退避；一次重试周期耗尽后冷却再试，不丢弃任务。
- 角色删除与头像替换会在同一个 SQLite 事务中登记 `delete_avatar` 任务，由 Outbox 异步回收旧文件；清理器仅允许删除配置的受管头像目录内文件，仍被其他角色引用、路径越界或已经不存在的文件均会安全跳过。
- `processing` 任务使用 5 分钟租约；worker 在向量写入后异常退出时，租约到期可自动恢复并安全重放。过期的新增任务若发现 SQLite 记忆已被删除，只会清理对应向量，不会复活旧记忆。
- 正常情况下后台 worker 每 5 秒轮询并尽快同步；短暂延迟或向量服务故障期间，SQLite 记忆仍是权威数据，但该记忆可能尚未参与向量召回。
- 短期交接窗口在提纯失败期间继续兜底，并受到批次上限保护。
- 新增完全离线的 SQLite 与函数替身测试，不需要访问对话模型、Embedding API 或真实 ChromaDB。

> 当前范围说明：长期记忆是低优先级的 Prompt 辅助信息，不是事实数据库或人脑模拟。近期有效对话始终比长期记忆更接近当前状态；本轮只解决明显的新旧信息默认选择问题。

### 7. Prompt Token 范围观测

- `GET /sessions/{session_id}/compile_prompt` 在原有 `messages` 外返回 `token_estimate`，提供总字符数、Token 估算值、宽松上下界和各上下文区段占用。
- 统计直接基于最终实际发送格式的 messages，区分角色设定、近期历史、场景、认知、状态、世界书、长期记忆、图谱和当前问题。
- 当前使用无需额外依赖的混合中英文启发式估算，结果明确标记为非精确值，不用于计费核算。
- 正常聊天装配会输出不含 Prompt 正文的 `[PROMPT METRICS]` 汇总日志，便于观察真实角色卡和对话的体积分布。
- 第一版只做观测，不裁剪 Prompt、不设置全局硬预算，也不为缓存冻结或改变检索结果。

### 8. 轻量 Graph RAG 质量修复

- `GraphEntity.aliases` 保存可选的明确昵称和简称；写入时进行 Unicode、大小写和重复规范化，并拒绝“他/她/它/这里/那个”等通用代词。旧实体的别名字段允许为空，无需回填。
- 检索先把 Persona 继承链中的写时复制实体折叠为名称级有效图。同名实体和相同三元组由离当前分支最近的记录覆盖祖先记录，不再把新旧描述持续用分号拼接。
- 2-hop 改为真正的两层邻接遍历：`A → B → C` 查询 A 时可以召回 B→C，但不会继续召回第三层；关系遍历可双向到达，输出仍保留原始方向。
- “用户”和当前角色名继续作为高连接枢纽受到扩展限制，避免从通用节点把整张关系网注入 Prompt。
- 关系按 hop、分支代际、重要性和稳定次级键确定性排序，继续服从 `graph_min_importance` 与 `graph_max_relations`。
- 本轮没有引入图谱时态状态机、LLM 查询时消歧、图向量或新图数据库。对应迁移：`a9b8c7d6e5f4_add_graph_entity_aliases.py`。

---

## 快速开始

以下命令均在仓库的 `app-backend/` 目录中执行。从仓库根目录进入：

```bash
cd app-backend
```

### 1. 安装依赖

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 2. 配置环境变量

在后端目录 `app-backend/` 中创建 `.env` 文件（不是仓库根目录）：

```dotenv
# 对话模型的 API Key
CHAT_API_KEY=sk-xxxxxxxxxxxxxxxx

# Embedding 模型的 API Key（可与 CHAT_API_KEY 相同）
EMBEDDING_API_KEY=sk-xxxxxxxxxxxxxxxx

# 小米 MiMo 语音合成 API Key
MIMO_API_KEY=sk-xxxxxxxxxxxxxxxx

# 公网访问保护密钥（留空则本地开发免鉴权）
ACCESS_API_KEY=
```

### 3. 修改模型配置

首次配置可复制 [config.yaml.example](config.yaml.example) 为 `config.yaml`（PowerShell：`Copy-Item config.yaml.example config.yaml`），再替换示例中的聊天/嵌入 API 地址与模型 ID。已有配置请先备份后合并，不要覆盖。示例仅列常用字段，不含密钥；密钥继续放在 `.env` 中，语音功能在示例中默认关闭。

创建或编辑本地 `config.yaml`（见下方[配置说明](#配置说明)），至少填写 `chat_base_url` 和模型名称。可以只填写需要覆盖的配置项，启动时会自动补齐其余字段；文件不存在时会自动生成默认配置，但仍需按实际服务修改连接和模型。

`config.yaml` 仅在本地保存，已从 Git 跟踪中移除并由后端 `.gitignore` 忽略。配置默认值和升级规则维护在 `core/config.py` 的 `CONFIG_SCHEMA` 与迁移逻辑中；新增字段自动补齐并回写，保留已有配置值。

### 4. 启动服务

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

启动后终端会打印本机局域网 IP，供手机/其他设备在同一 Wi-Fi 下访问。

---

## 配置说明

所有非敏感配置集中在 `config.yaml`，修改后重启生效；部分参数也可通过 `PUT /utils/settings` API 热更新并自动持久化。

常用配置见 [config.yaml.example](config.yaml.example)，完整字段、类型及默认值以 [CONFIG_SCHEMA](core/config_schema.py) 为准。示例的地址与模型名必须替换，TTS 在示例中默认关闭；缺少 YAML 时正常启动会使用 Schema 默认值生成配置，两者不应混为可直接连接服务的个人配置。

`core.config` 兼容入口继续读取 `.env` 和 YAML、补齐内存默认值，导入或构造 `Settings` 不保存文件。正常启动取得运行权后、数据库迁移前显式保存必要的配置补齐结果，保存失败会阻止启动；设置接口仍在原子保存成功后发布运行状态。工具若只需配置定义或类，可分别导入 `core.config_schema`、`core.config_settings`，两者导入不读取运行配置；需主动保存时调用 `Settings.persist_normalized()`。独立 Alembic 命令不回写 YAML，现有数据库初始化方式不变。

聊天、记忆、翻译和语音预处理使用 `llm.chat_base_url`，嵌入使用 `llm.embedding_base_url`；各自密钥由 `.env` 提供。`default_chat_model` 与思考开关独立；旧模型槽用于兼容和初始化回退。`model_profiles` 可补充模型显示名称与适配信息。

修改监听端口直接使用 Uvicorn 的 `--port`，例如 `uvicorn main:app --host 127.0.0.1 --port 8080`，并在前端「设置 → 连接与安全 → 服务器连接地址」填写 `http://127.0.0.1:8080`。前端页面端口与后端 API 端口分别配置。

### 动态可调参数（通过 `PUT /utils/settings` 无需重启）

以下列表以 `schemas.SettingsUpdate` 为准。检索打分权重、祖先权重、去重阈值和图谱阈值目前不属于 HTTP 更新接口的字段，应修改 YAML 后重启。

`temperature` · `max_tokens` · `reasoning_mode` · `context_history_limit` ·  
`memory_handoff_margin` · `retrieval_top_k` · `retrieval_context_turns` ·
`retrieval_query_max_chars` · `retrieval_min_importance` · `retrieval_max_distance` ·
`lorebook_scan_depth` · `lorebook_token_budget` · `lorebook_max_recursive_passes` ·  
`cognition_max_words` · `retrieval_half_life_turns` · `retrieval_candidate_multiplier` ·  
`top_p` · `presence_penalty` · `frequency_penalty` · `repetition_penalty` · `reasoning_effort`

---

模型调试日志默认关闭，可在 `config.yaml` 的 `logging` 节设置 `llm_debug_enabled: true` 后重启。默认路径为 `logs/llm_debug.log`，每份 1 MiB、另保留 3 份备份；请求、正文和思考只记录有界摘录，配置中的密钥会被替换。异步聊天的写入、轮转和关闭文件在工作线程执行，取消会等待在途日志操作结束，日志故障不会让聊天失败。普通运行日志使用宿主 Python logging，不输出 TTS 台词、供应商响应正文或异常正文。详细预算、任务关联与旧日志保留规则见[日志与诊断](../docs/architecture/BACKEND.md#日志与诊断)，示例见 [config.yaml.example](config.yaml.example)。

## API 参考

完整请求、响应和前后端契约统一维护在根目录的 [API 总表](../API_TABLE.md)，记忆筛选、继承和故事导航规则见 [记忆模块 API](../docs/api/MEMORY_API.md)。

> 业务 API 在 `.env` 中设置 `ACCESS_API_KEY` 后需携带 `X-API-Key: <your_key>`。静态头像 `/assets/avatars/*` 公开访问；内置 `/docs`、`/redoc` 和 `/openapi.json` 目前也未受该依赖保护。
>
> 不再支持通过 `?api_key=` 或 `?token=` 传递长期密钥，避免密钥进入访问日志、浏览器历史或 Referer。
>
> 本地开发时留空 `ACCESS_API_KEY` 即可免鉴权。

### 静态资源认证约定

- **头像与缩略图**：`/assets/avatars/{filename}`（原图）与 `/assets/avatar-thumbs/{preset}/{filename}`（按需生成的 `sm` / `card` WebP 缩略图）均为公开静态地址，图片组件可以直接访问，不需要认证请求头。缩略图独立缓存于 `assets/avatar_thumbs/` 并带分级 `Cache-Control` 缓存头，Outbox 删除未引用原图时会同步清理派生缩略图；不得在头像 URL 中拼接长期 API Key。
- **音频**：后端返回 `/audio/{filename}` 相对 URL。该资源不是公开静态文件，客户端必须使用带 `X-API-Key` 请求头的下载请求获取临时文件后播放。
- **外部绝对 URL**：后端若返回外部绝对资源 URL，该 URL 必须本身公开或为短期签名地址，客户端不会向外部域名发送本后端的长期 API Key。

各业务端点的路径、分页参数、请求和响应示例统一见 [API 总表](../API_TABLE.md)，本页不再重复维护接口表。

---

## 目录结构

```
app-backend/
├── main.py                  # ASGI 入口：app = create_app()
├── config.yaml              # 自动生成的本地运行时配置（Git 忽略）
├── config.yaml.example      # 不含密钥的常用配置示例
├── .env                     # 敏感密钥（不提交）
├── requirements.txt
├── application/
│   ├── factory.py           # 应用、CORS、静态资源与路由装配
│   ├── lifecycle.py         # 配置显式保存、数据库迁移与后台任务生命周期
│   ├── group_runtime.py     # 数据库运行权与群聊中断候选处理
│   └── banner.py            # 启动地址提示
├── scripts/
│   ├── README.md            # 显式维护命令说明
│   ├── query_db.py          # 数据库概览
│   ├── query_session_messages.py # 会话消息查询
│   └── clear_db.py          # 数据重置（保留原有终端确认）
│
├── core/
│   ├── models.py            # SQLAlchemy ORM 模型定义
│   ├── database.py          # 数据库连接、Session 工厂与迁移函数（由 lifespan 调用）
│   ├── config.py            # 配置兼容入口，读取 .env + config.yaml，不隐式保存
│   ├── config_schema.py     # 配置字段与默认值，导入无 I/O
│   ├── config_settings.py   # Settings 类、内存规范化与显式持久化编排
│   ├── config_storage.py    # YAML 读取与原子保存
│   ├── auth.py              # X-API-Key 鉴权依赖
│   ├── locking.py           # 会话级 asyncio.Lock 锁管理
│   └── utils.py             # 工具函数（获取本机 IP 等）
│
├── routers/                 # 路由层 (轻量级，仅负责 HTTP 路径定义、参数校验与异常封装，具体业务委托给 services)
│   ├── chat.py              # /chat 与 /chat/stream 及 /chat/switch_candidate
│   ├── sessions.py          # /sessions 端点（分页历史、消息/记忆管理、调试等）
│   ├── characters.py        # /characters 端点
│   ├── lorebooks.py         # /lorebooks 端点（导入、详情、编辑、绑定等）
│   ├── audio.py             # 受鉴权保护的音频下载
│   └── utils.py             # /upload/avatar 与 /utils/tts 端点
│
├── services/                # 业务服务层 (高内聚核心业务逻辑，分包管理)
│   ├── media/
│   │   ├── character_card_parser.py # JSON/PNG 角色卡、元数据与 Prompt DSL 规范化
│   │   ├── tts_text.py       # 无 I/O 的台词规则、提示词、校验与安全回退
│   │   ├── tts_cache.py      # 缓存命名、文件读写与按修改时间淘汰
│   │   └── audio_service.py # 音频文件查找与旧格式恢复
│   ├── conversation/        # 对话与会话相关业务服务
│   │   ├── reply_parser.py  # 单聊/群聊共用回复、状态增量与流式前缀解析
│   │   ├── chat_engine.py   # LLM 执行引擎（大模型请求参数合并与响应结构化解析）
│   │   ├── chat_turn_service.py # 对话回合控制服务（管理锁回滚、SSE 等事务边界）
│   │   ├── context_assembler.py # 对话上下文装配服务（装配检索、对话历史等拼装 Prompt）
│   │   ├── context_compression.py # 单聊滚动摘要、来源校验与分支基线
│   │   ├── message_service.py # 消息生命周期管理服务
│   │   ├── group/           # 群聊业务，职责入口见群聊架构文档
│   │   │   ├── session_service.py # 群聊创建、来源快照与删除
│   │   │   ├── query_service.py # 群聊详情、候选与成员预览查询
│   │   │   ├── operation_service.py # 接受请求、候选选择与撤回
│   │   │   ├── background_service.py # 后台任务派发与恢复
│   │   │   ├── round_service.py # 整轮导演调度与角色生成编排
│   │   │   ├── director_service.py # 导演上下文、协议与决策校验
│   │   │   ├── context_service.py # 成员个人上下文与角色状态装配
│   │   │   ├── call_snapshot.py # 模型调用快照、预算与恢复参数
│   │   │   ├── generation_service.py # 角色模型调用、解析与清理
│   │   │   ├── history_service.py # 轮次、候选历史与个人可见记录
│   │   │   ├── candidate_state.py # 候选生命周期转换
│   │   │   ├── execution_scope.py # 执行权与持久目标校验
│   │   │   ├── checkpoint_service.py # 检查点、预算与请求终态
│   │   │   ├── dispatch_service.py # 业务调度与完成标记
│   │   │   ├── turn_plan.py # 回应依据与调度兼容入口
│   │   │   ├── legacy_protocol.py # 旧候选协议与审计兼容
│   │   │   ├── unit_protocol.py # 可见内容单元协议
│   │   │   ├── unit_service.py # 单元保存与个人可见投影
│   │   │   └── audit_service.py # 调度审计记录
│   │   ├── prompting/       # 单聊与群聊共用的 Prompt 编译与估算
│   │   │   ├── compiler.py # Prompt 编译入口与群聊输入适配
│   │   │   ├── templates.py # 角色卡模板、占位符和输出协议
│   │   │   ├── examples.py # 对话示例解析与兼容回退
│   │   │   ├── lorebook.py # 世界书内容编译与深度插入
│   │   │   ├── context.py # 世界书匹配、记忆展示和动态背景
│   │   │   ├── layout.py # 消息前缀、历史转换与背景定位
│   │   │   └── token_estimator.py # 启发式 Prompt Token 范围估算服务
│   │   ├── retrieval_query_service.py # 上下文化检索查询生成器
│   │   ├── session_query_service.py # 单聊列表、详情、当前故事历史与候选批量读取
│   │   └── session_service.py # 创建、删除、分支与回复保存；兼容原查询入口
│   ├── infrastructure/      # 底层基础设施与服务客户端
│   │   ├── clients.py       # Chroma/SQLite 客户端连接管理
│   │   ├── llm_logger.py    # LLM 输入输出专门调试日志器
│   │   ├── llm_provider.py  # 统一大模型服务适配器接口（解耦 SDK 调用）
│   │   ├── tts_provider.py  # 语音请求构造、单次 POST 与音频响应解码
│   │   └── outbox_worker.py # 发件箱后台异步任务处理器（向量同步、音频/头像清理与延迟退避）
│   ├── lorebook/            # 世界书引擎
│   │   ├── ahocorasick.py   # Aho-Corasick AC自动机快速多词匹配算法
│   │   ├── lorebook_engine.py # 世界书加载、递归扫描与 Token 预算裁剪引擎
│   │   └── parse_lorebook.py # SillyTavern 格式世界书 JSON 导入与解析
│   ├── memory/              # 记忆与知识图谱相关服务
│   │   ├── cognition_service.py # Persona 认知更新服务
│   │   ├── graph_service.py # 知识图谱 Graph RAG 增强关系检索服务
│   │   ├── memory_extraction_service.py # 长期记忆提取、剪裁与来源范围限制服务
│   │   ├── memory_manager.py # RAG 检索粗排与精排计算、记忆库接口层外观模式（Facade）
│   │   ├── persona_lineage.py # Persona 继承树追溯与分支 turn 计算服务
│   │   ├── session_memory_query_service.py # 记忆分页、分类统计与角色故事导航
│   │   └── session_memory_service.py # 会话专属记忆管理服务
│   ├── character_service.py # 角色卡增删改查业务服务
│   ├── parse.py             # 旧角色卡/回复解析路径的兼容导出
│   └── tts_service.py       # 模型预处理与客户端生命周期、缓存和消息绑定
│
├── schemas.py               # Pydantic 请求/响应模型
├── alembic.ini              # Alembic 数据库迁移配置文件
├── alembic/                 # Alembic 数据库迁移版本控制目录
│
├── tests/                   # 按职责分组的自动回归与手动场景
│   ├── __main__.py          # python -m tests：临时工作区运行入口
│   ├── README.md            # 测试指南与新增约定
│   ├── api/                 # 接口、鉴权与路由服务边界
│   ├── conversation/        # Prompt、分叉、对话回合和上下文
│   │   ├── group/           # 群聊业务与成员记忆链路回归
│   │   └── prompting/       # 角色卡兼容、完整消息快照与 Token 估算
│   ├── support/group/       # 群聊共用建库、造数与模型替身
│   ├── memory/              # 提纯、版本、检索与图谱
│   ├── infrastructure/      # 迁移、资源清理、Embedding 与 Outbox
│   ├── core/                # 配置系统
│   ├── lorebook/            # 世界书规则
│   ├── parsing/             # 回复解析
│   ├── tts/                 # 语音文本预处理
│   └── manual/              # 显式运行的旧式场景与真实服务抽查
│
└── data/
    ├── data.db              # SQLite 关系型数据库文件 (WAL 模式)
    ├── chroma_data/         # ChromaDB 向量文件夹
    └── audio_cache/         # 合成音频文件本地缓存目录 (.mp3)
```

---

## 测试

在后端目录使用当前虚拟环境运行：

```bash
python -m tests
python -m tests --group memory
python -m tests --group conversation/prompting
python -m tests --group conversation/group
python -m tests --group conversation --pattern test_branch_context_boundary.py
```

Windows 未激活环境时使用 `.\venv\Scripts\python.exe -m tests`。

GitHub Actions 在 Python 3.12 / Ubuntu 24.04 上运行同一隔离入口；配置与排查见[持续集成说明](../docs/development/CI.md)。

入口会创建临时工作区、临时数据库和服务配置，再执行自动回归；不会复制日常开发的密钥或数据。需要真实模型、持久数据库或本地角色卡的场景保留在 `tests/manual/`，不参与默认发现。

目录职责、调试方式和手动脚本的使用边界统一维护在 [测试指南](tests/README.md)。

---

## 注意事项

- **保守 CHARX 导入**：`app.max_charx_size_mb` 默认 20 MiB，独立于 PNG/JSON 和头像限制，修改后重启生效。请求体解析前鉴权与累计限流量，只允许一个文件、最多三个并发上传；ZIP 条目校验失败也消耗预算并缓存。显式 CCv3 导入计划报告兼容性，新建、追加素材和更新已有角色设定分开约束。素材按内容去重，新增摘要迁移并保留旧库升级链。单进程服务最多三个预览，有效期 15 分钟；lifespan 每 60 秒清理过期文件。保存响应丢失可查询回执恢复结果。固定大小、像素、状态与错误码见根目录 API 总表。

- **手动多立绘**：`services/media/character_portraits.py` 管理独立图片资源与剧情节点选择；新增 `character_portraits`、Persona 初始选择和消息选择列，通过 Alembic 升级保留旧卡旧故事。图片用 Pillow 校验 PNG/JPEG/WebP 内容、大小和像素数，存入既有头像资源目录；删除沿用 Outbox 并复核头像和立绘引用。无额外资源时沿用头像，不触发情绪、开场或脚本规则。HTTP 契约见根目录 API 总表。

- **单用户私有部署限制**：本项目为单用户私有部署设计，未隔离多租户的数据库与 ChromaDB 集合。如果在公网或多端部署，请务必在 `.env` 中指定 `ACCESS_API_KEY` 以保护接口安全。
- **密钥传输边界**：长期 `ACCESS_API_KEY` 只允许放在 `X-API-Key` 请求头中，禁止拼接到头像、音频或其他 URL。生产环境还必须启用 HTTPS，避免请求头在传输途中被窃听。
- **缺失音频恢复**：重新请求 `POST /utils/tts` 并传入原 `message_id`、音色和语速可重新生成。直接下载缺失的版本化文件目前返回 `404`，不能承诺透明恢复；详见根目录 API 文档。
- **历史分页性能**：通过 `/sessions/{id}/history` 查询历史记录时，参数 `before_id` 可作为分页游标，强烈建议前端在聊天页初始化时分步拉取（如每次获取 50 条），并在滚动触顶时按需往前拉取，避免长会话引起的内存暴涨。
- **删除接口兼容**：角色、会话、消息和世界书删除提供 `DELETE` 与 `POST .../delete` 两种路径。记忆删除目前只有 `DELETE /sessions/{session_id}/memories/{memory_id}`，没有 POST 别名。

CHARX 安全回归：`python -m tests --group infrastructure --pattern test_charx_upload.py` 覆盖鉴权前零读取、声明/流式总量限制、并发及空闲超时；`python -m tests --group parsing --pattern test_charx_import.py` 覆盖解析预算、去重、兼容计划、回执恢复和共享文件回收。

CHARX 动图按原始字节保留 GIF/APNG/WebP，预览仅展示静态首帧；后端逐帧校验，单图最多 300 帧，所有帧计入累计 2.5 亿像素预算。播放效果需按客户端验收。
