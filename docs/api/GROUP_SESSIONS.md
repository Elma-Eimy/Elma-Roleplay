# 群聊创建与管理 API

## 共同群聊与提示词预览（2026-11-11）

新发送与重新生成的候选冻结 `shared_chat=true`。用户消息和角色正文对当时在场的成员可见；角色复用单聊的 reply/status/state_update XML 与容错解析，导演选择下一位发言者及主要回应依据，或结束本轮。不调用知情裁决、格式转换或亲历审查。内部继续保存全文单元以兼容候选和检查点；这不是角色输出要求，也不表示模型判断过内容类型。

轮次列表保留所选候选的 `utterances`。重新生成期间和失败后，额外返回尚未采用的最新共同群聊 `pending_candidate`（`candidate_id`、`status`、`error_code`、`utterances`），使已保存的新回复可逐条展示而不更改旧候选选择；成功采用后该字段为 null。没有待展示候选时同样为 null。

旧候选的正文、权限和快照不变。旧裁决或带退役生成/审查策略的候选通过 HTTP 续接时返回 409，提示旧执行链路已移除、需要重新生成，不把旧私密内容改为公开。新共同群聊候选按检查点续接，不重放已保存回复。

`GET /group-sessions/{session_id}/members/{persona_id}/compile_prompt` 返回当前所选候选之后该成员的 `messages`、`token_estimate`、`candidate_id` 和 `revision`。复用实际生成的上下文装配入口，不调用聊天模型、不推进候选。这是当前组装预览，不是历史请求存档。尚无轮次、无个人上下文或成员不属于本群时返回 422，候选并发变化时返回 409。仅供操作者查看，不向其他角色提供。区段统计和来源位置见[单聊 Prompt 预览](SESSIONS.md#get-sessionssession_idcompile_prompt)。

[API 总表](../../API_TABLE.md) · [文档导航](../README.md)

当前支持 2–5 名在场 AI 成员的群聊管理、运行中共同设定编辑、成员暂离（静音）与动态增减/恢复、后台整轮生成、候选操作和请求恢复查询，全部沿用 `X-API-Key` 鉴权。群聊接口拒绝单聊 ID，旧单聊接口拒绝群聊 ID，均返回 409。没有手动选发言者接口。`can_generate` 为运行权可用且正在接收任务的布尔值，Mock 固定为 false。

群聊路径与请求中的资源 ID（含成员角色及来源单聊 ID）范围为 1–9223372036854775807；版本及 offset 范围为 0–9223372036854775807，limit 和 max_steps 继续使用各自更小的上限。超范围参数在资源加载或 SQL 绑定前返回 422，不派发模型、不消费请求 UUID、不确认上一轮。范围内但不存在的 ID 仍返回 404；合法的大 offset 返回空页。

## 成员记忆浏览

`GET /group-sessions/{session_id}/members/{persona_id}/memories` 只读该成员的入群继承快照及群内已确认、仍采用的有效来源，不访问来源单聊或其他成员，不调用 Embedding 或生成模型。返回 SQLite 正文，`indexed` 表示群聊向量索引的同步状态；向量索引不是业务正文来源。

查询参数：`q` 最长 1000 字；`scope=all/local/inherited`（默认 all）；`status=active/superseded/all`（默认 active）；`limit` 为 1–100（默认 20），`offset` 为 0–9223372036854775807。全文替换和局部撤回沿用已有记忆有效性规则，部分失效时有效列表只展示保留片段，历史列表保留原卡。

返回 `items/total/limit/offset/has_more/facets`，结构复用单聊记忆浏览。每条包含 `id/content/memory_type/importance_score/is_local/is_superseded/created_at/indexed`；旧来源缺少时间时 created_at 为 null。facets 包含有效总数、群内有效、继承有效与历史原卡数，按搜索词计数。成员不属于本群返回 404；单聊类型冲突返回 409；非法参数返回 422。

同时支持对成员**群内有效本地记忆卡片**（`is_local = true` 且 `is_superseded = false`）进行手动编辑与软删除：卡片不存在、非本成员或已软删除返回 `404`；存在活跃后台操作、成员已软退场（`left_at` 非空）、继承快照（`is_local = false`）、已替代历史原卡（`is_superseded = true`）以及未确认或当前不可见卡片均返回 `409`：

- `PUT /group-sessions/{session_id}/members/{persona_id}/memories/{card_id}`：`content` 去首尾空白后须为 1–500 字，写入 `manual_content` 并置 `indexed = false`，入队 `sync_group_card` 更新向量索引（不改写原 `parts_json` 与 `group_memory_captures.cards_json`）。返回 `{ message, memory }`。

<!-- request-example: PUT /group-sessions/{session_id}/members/{persona_id}/memories/{card_id} -->
```json
{
  "content": "更新后的群内事实记忆"
}
```

- `POST /group-sessions/{session_id}/members/{persona_id}/memories/{card_id}/delete`：设置 `deleted_at` 与 `indexed = false`，入队 `sync_group_card` 清理对应向量索引。返回 `{ deleted_memory_id, persona_id }`。

## 创建

`POST /group-sessions` 返回新建群聊详情，状态码 200。要求 2–5 名成员，数组顺序成为初始 slot 1–5，同一角色卡不能重复加入。标题和昵称为 1–50 字（默认“新的群聊”和“用户”），首尾空白移除；共同设定最多 20000 字，空白归一为 null；可选 `pacing` 指定软性聊天节奏档位（`concise` / `balanced` / `lively`，默认 `balanced`）。请求及嵌套模型拒绝未知字段。

<!-- request-example: POST /group-sessions -->
```json
{
  "title": "酒馆会面",
  "user_nickname": "旅人",
  "shared_setting": "众人在边境酒馆初次相遇",
  "members": [
    {"character_id": 11, "origin": {"mode": "card"}, "greeting_index": null, "greeting_content": "欢迎来到酒馆，{{user}}。"},
    {"character_id": 22, "origin": {"mode": "single_snapshot", "session_id": 120}}
  ]
}
```

`card` 从原卡起步，不能指定非空来源 ID。成员可带 `greeting_index`（null/缺省为默认 `first_mes`，非负整数为 `extensions.alternate_greetings` 原数组索引）和 `greeting_content`（最多 20000 字的编辑稿，非 null 时覆盖选中正文，空白表示跳过）。备用索引越界或内容不是文本时返回 422，不跳过空项重编号。保存前沿用单聊的角色/用户占位符替换规则，替换后同样限制 20000 字。

开场对全员可见，按成员 slot 排列，在创建事务内冻结到成员起点，不插入用户消息、轮次、候选或后台任务。混合来源逐人处理；`single_snapshot` 不插入开场，拒绝非 null 的开场索引或编辑稿。创建本身不触发生成。有公开开场时，首轮也可用 `mode="observe"` 旁观继续聊。开场供导演与角色上下文读取，不直接登记成待提纯的角色生成发言；全员可读不等于全员亲身参与其中事件。旧群聊不回填，后续改卡、重试、切候选或撤回都不改写开场。

`single_snapshot` 必须指定同角色的单聊来源，导入创建时当前已保存状态与记忆，不支持任意历史时点。来源正在处理时返回 409；所有成员和快照在同一事务提交，失败整体回滚。

快照包括当前 active 候选的状态和已保存认知；记忆只复制有效视图中可见且未被隐藏的卡，当前未确认的本地消息来源被排除，祖先遵守分叉边界，手动无来源卡与有效整理摘要保留。有多组独立来源的卡仅复制一组在当前故事内核验通过的消息指纹，没有完整有效组时跳过该卡。来源后续改写、删除或撤销整理不改变快照。新候选生成发言时按个人话题匹配入群快照和本群已确认的新卡，最多三张，发送下一条用户消息确认本轮时，服务端为采用候选中的知情成员登记异步提纯；请求重放沿用同一回执与任务。群内新卡保存在服务端。提纯产生的个人认识和关系印象进入该成员后续新建候选的角色输入，成员详情中的状态仍表示入群起点。

创建没有持久幂等请求 ID。超时或断连不能自动重发 POST；已派发的数据库操作可能完成提交。客户端应先查询群聊列表确认结果。

## 列表与详情

`GET /group-sessions?limit=20&offset=0`：limit 为 1–100，offset 非负，按 updated_at、id 倒序稳定分页（轮次、发言、候选操作均刷新 updated_at）。返回 `{sessions, total, limit, offset, has_more}`，每群只出现一次，不含记忆正文。旧 `/sessions` 列表和角色记忆导航均排除群聊。

`GET /group-sessions/{session_id}` 返回单个群聊。列表中的元素和详情结构相同（含 `pacing` 档位与 `group_revision`）；`last_message` 为 null（无有效轮次）或 `{"role": "assistant"|"user", "speaker_name": "..." | null, "content": "...", "created_at": "..."}`（返回最新未撤回轮次所选候选的最后一条发言，无发言时回退到该轮用户输入，旁观模式无发言时显示 `（旁观继续聊）`）：

```json
{
  "kind": "group",
  "session_id": 201,
  "title": "酒馆会面",
  "user_nickname": "旅人",
  "shared_setting": "众人在边境酒馆初次相遇",
  "pacing": "balanced",
  "created_at": "2026-11-04T10:00:00",
  "updated_at": "2026-11-04T10:00:00",
  "can_generate": false,
  "group_revision": 0,
  "last_message": null,
  "members": [
    {
      "persona_id": 301,
      "slot": 1,
      "is_muted": false,
      "left_at": null,
      "greeting_content": "欢迎来到酒馆，旅人。",
      "character": {"id": 11, "name": "角色 A", "avatar_path": null},
      "state": {
        "affection_score": 0,
        "current_mood": null,
        "cognition_state": null,
        "current_scenario_override": null,
        "role_state": {},
        "portrait_base": 0
      },
      "origin": {
        "mode": "card",
        "snapshot_version": 1,
        "captured_at": "2026-11-04T10:00:00",
        "source_session_id": null,
        "source_persona_id": null,
        "inherited_memory_count": 0
      }
    }
  ]
}
```

上例仅展示一名成员的字段，实际创建要求 2–5 名成员（在场成员 `left_at` 为 null，已软退场成员保留 `left_at` 时间戳且历史发言与记忆继续可查）。Persona ID 是稳定成员标识，不能使用昵称或 slot 代替身份。来源 ID 仅作审计，不表示来源当前仍存在；角色卡本身仍可编辑，冻结的是人格起点与继承事实。

## 只读轮次历史

`GET /group-sessions/{session_id}/rounds?limit=20&offset=0`：limit 为 1–100，offset 非负，按 round_index 倒序分页。返回 `{rounds, total, limit, offset, has_more}`，每个元素包含 round_id、round_index、candidate_id、status、confirmed、revision、finish_reason、error_code、user_mode（`message` / `observe`）、user_content、created_at、utterances、portraits 与 pending_candidate。status 为 generating、awaiting_confirmation 或 failed；confirmed 独立表示是否已确认。

revision 为所选候选的持久化版本；finish_reason 为正常停止的 wait_user、no_visible_basis、step_limit 或 null，error_code 为失败时的非敏感错误码或 null。旧 v1 候选可没有正常停止原因，前端以已有 status 展示；候选缺失时 revision/finish_reason/error_code 返回 null。不返回导演审计 JSON。

utterances 按轮内 sequence 正序，每项为 `{item_id, sequence, speaker_persona_id, speaker_name, content, created_at}`。仅返回各轮所选候选，用户原文只在 user_content 出现一次；失败候选保留已经提交的前缀。分页以整轮为单位，不截断单轮发言。reasoning、导演理由、知情行和内部状态增量不进入响应。

此接口面向故事操作者，能够读取故事中保存的完整正文，包括角色间的私密内容；不能把该响应作为任何角色的个人上下文。角色生成仍使用后端按成员过滤的独立查询。不存在的群聊返回 404，单聊目标返回 409，分页参数错误返回 422，鉴权沿用 X-API-Key。

普通轮次列表排除撤回记录，但编号不复用。响应新增 `can_generate` 和 `current`，后者在同一读快照返回 group_revision、latest、active_operation 与 capabilities；不会改变选择、确认或运行期限。详情及列表摘要也返回独立的 group_revision，不能以候选 revision 代替它。离线 Mock 只读取虚构轮次样本，不模拟生成或知情判断。

## 接受与候选操作

全部写请求拒绝未知字段。client_request_id 为客户端在提交前生成的 UUID；expected_group_revision 为会话版本。observed_round_id、observed_candidate_id、observed_candidate_revision 为上次读取的 current.latest，首轮发送时全部为空；后续三者必须同时提供。操作路径的 round_id 必须与所见轮次一致，候选必须属于该群该轮。以下示例 ID 仅说明结构。

`POST /group-sessions/{session_id}/rounds` 支持 `mode`（`message` / `observe`，默认 `message`）。普通消息模式下接受原文（1–20000 个码点，保留首尾空白但拒绝纯空白）；`mode="observe"` 为旁观继续聊，要求 `user_content` 为空字符串或省略（默认 `""`）且群聊存在可用开场白或历史轮次。可选 model、thinking_mode（inherit/enabled/disabled）、reasoning_effort，以及兼容字段 max_steps（默认 4，1–6；新候选不再将它作为发言条数上限）。只有新消息与回执一起提交才确认上一成功轮次，后续生成失败不解冻上一轮。

新候选冻结 `director_ending=true`，每条发言保存后重新调用导演，只有导演结束才完成。旧快照缺少该字段时沿用原条数、检查点与续接语义，不自动转成新策略。

<!-- request-example: POST /group-sessions/{session_id}/rounds -->
```json
{"client_request_id":"00000000-0000-4000-8000-000000000001","expected_group_revision":0,"observed_round_id":null,"observed_candidate_id":null,"observed_candidate_revision":null,"user_content":"  大家好。  ","thinking_mode":"inherit","max_steps":4}
```

`POST /group-sessions/{session_id}/rounds/{round_id}/regenerate` 使用已保存的原文创建新候选，不允许重传原文；可带相同生成选项。新候选完整成功后才切换选择，失败保留旧选择。

<!-- request-example: POST /group-sessions/{session_id}/rounds/{round_id}/regenerate -->
```json
{"client_request_id":"00000000-0000-4000-8000-000000000002","expected_group_revision":2,"observed_round_id":301,"observed_candidate_id":401,"observed_candidate_revision":5,"max_steps":4}
```

`POST /group-sessions/{session_id}/rounds/{round_id}/resume` 显式续接 target_candidate_id/target_candidate_revision 对应的失败候选，沿用冻结参数，不接收新的生成选项；损坏前缀、缺快照或切服时拒绝。`POST /group-sessions/{session_id}/rounds/{round_id}/select-candidate` 只选择同轮成功候选；两者使用以下结构，实际请求各用不同 UUID。

<!-- request-example: POST /group-sessions/{session_id}/rounds/{round_id}/resume; POST /group-sessions/{session_id}/rounds/{round_id}/select-candidate -->
```json
{"client_request_id":"00000000-0000-4000-8000-000000000003","expected_group_revision":4,"observed_round_id":301,"observed_candidate_id":401,"observed_candidate_revision":5,"target_candidate_id":402,"target_candidate_revision":3}
```

`POST /group-sessions/{session_id}/rounds/{round_id}/discard` 只撤回最新未确认轮次，保留原文、候选及回执，不撤销更早确认。

<!-- request-example: POST /group-sessions/{session_id}/rounds/{round_id}/discard -->
```json
{"client_request_id":"00000000-0000-4000-8000-000000000004","expected_group_revision":4,"observed_round_id":301,"observed_candidate_id":401,"observed_candidate_revision":5}
```

send/regenerate/resume 返回 202，select/discard 返回 200，结构为 `{operation_id, request_id, kind, status, accepted}`。status 为 queued/running/succeeded/failed；accepted 保存接受时的 `{round_id, candidate_id, group_revision, candidate_revision, kind}`，不能用旧回执覆盖当前选择。相同 UUID 与规范化请求优先返回原回执；换动作、正文、目标、路径轮次或版本返回 409。省略的思考选项与 inherit 等价，正文仍逐字参与指纹。

同会话存在活动生成时，只接受读取或已接受请求的重放，不接受新的发送、重生成、续接、选择、撤回或删除。HTTP 断连不取消已接受任务。不要通过自动重发聊天 POST 恢复结果；网络错误和 404 也不能证明请求未被接受，应保留原 UUID 继续查询。手动重试提交必须使用原 UUID 和原请求。

每个导演调度或角色生成步骤只调用一次模型。非法输出、空正文、网络错误、截断或超时按原检查点失败，保留已提交的发言；不再执行格式纠正重试、JSON 转换或发言审查。角色回复复用单聊 XML 解析，导演只返回调度动作。

新候选每次显式执行最多调用模型 64 次、总时限 300 秒，单次模型超时仍使用冻结配置。这是资源保护，不是整轮发言条数或自然结束条件。触发资源保护时以兼容的 `status=failed`、`error_code=resource_paused` 保存暂停状态，`finish_reason` 不伪装为 step_limit 完成；前端显示“已暂停”并提供继续。暂停不会确认轮次、采用未完成重生成候选或触发记忆提纯。每次显式继续使用新的执行预算，沿同一候选检查点前进，不重放已保存正文或调度。

导演结束决定先与 finish 检查点保存，再提交最终完成；最后提交失败后续接为零次模型调用。旧候选仍按冻结的 `2K+1` 等额度处理，旧 step_limit 结果不重写。

`invalid_basis` 表示导演返回了不可用的回应来源；校验失败时不调用该角色。旧审查错误码仍可出现在历史候选里，但不再产生对应的模型审查调用。旧快照、正文和权限保留；内部服务与 HTTP 均拒绝恢复退役策略，不能用续接静默转为全文共享。是否提供续接以 `can_resume` 为准，Mock 不模拟真实模型规则。

## 请求与候选查询

`POST /group-sessions/{session_id}/operations/{operation_id}/cancel` 请求安全取消仍在排队或运行中的群聊生成任务（无请求体）。若任务仍在运行则触发取消、等待检查点收敛为 `failed`（`error_code: "cancelled"`）并保留已保存的发言前缀；若已结束则幂等返回 `200 OK`。返回结构复用 `GET /group-sessions/{session_id}/requests/{client_request_id}` 并额外附加 `cancel_requested` 布尔字段。运行权不可用返回 503，群聊或操作不存在返回 404，单聊 ID 返回 409。

`GET /group-sessions/{session_id}/requests/{client_request_id}` 返回回执的 operation_id、request_id、kind、status、revision、round_id、candidate_id、call_count、call_limit、created_at、started_at、deadline_at、finished_at、error_code，以及 accepted、round、candidate、current、can_generate。revision 属于本次操作，candidate.revision 属于候选，current.group_revision 属于会话。查询不会派发模型、增加额度或延长期限。未找到请求返回 404，可能仍在接受事务中；撤回后仍能查询原回执。

`POST /group-sessions/{session_id}/requests/{client_request_id}/resolve` 用于查询原请求返回 404 后，操作者主动核对并解除等待。传入原提交的群聊版本。旧版本机记录未保存版本时，先读取当前群聊版本再核对。

<!-- request-example: POST /group-sessions/{session_id}/requests/{client_request_id}/resolve -->
```json
{"expected_group_revision": 3}
```

成功返回 200 和 `{"accepted": false, "group_revision": 4}`。若已有该 UUID 的回执，`accepted` 为 true，客户端继续 GET 查询，不取消任务。若未受理且版本相同，服务端在写事务内复核回执并递增群版本，迟到的原提交因版本过期被拒绝。版本已经推进时重复核对不再递增。未受理且版本超前、正在执行其他操作或写锁冲突时返回 409。核对不创建轮次、不确认候选、不调用模型。客户端只在确认未受理且已读到新版本后清理待确认记录，保留未发送草稿。

`GET /group-sessions/{session_id}/requests/{client_request_id}/stream` 提供只读 SSE 实时事件流，不创建或重发生成任务、不改变候选选择，沿用 `X-API-Key` 鉴权（启用访问保护后缺少密钥或密钥错误返回 403，群聊或请求不存在返回 404，单聊目标返回 409）。事件帧为 JSON 对象：

- `snapshot`（重连/连接初始快照：`operation_id`、`round_id`、`candidate_id`、`kind`、`stage`、`call_count`、`live_utterance`、`saved_utterances`）
- `stage`（调度阶段切换：`director` / `speaking` / `finishing`）
- `speaker_start`（确定下一位发言者：`round_id`、`candidate_id`、`sequence`、`speaker_persona_id`、`speaker_name`）
- `reasoning_chunk` / `chunk`（当前发言者的思考增量与经 XML 尾部安全窗口过滤后的正文增量；思考内容仅作实时展示，不持久化入库）
- `utterance_saved`（单条发言原子落库通知，含完整 `utterance`、`revision` 与可选 `emotion_tag` / `affection_change`）
- `utterance_aborted`（未落库发言因取消、超时或失败中止）
- `done`（操作终态：`status`、`finish_reason`、`error_code`、`revision`；若订阅时任务已结束则直接返回单帧 `done` 并关闭）
- `fallback`（内存通道不可用或慢消费者触发降级，客户端应无感切回 `GET .../requests/{client_request_id}` 轮询）

`GET /group-sessions/{session_id}/rounds/{round_id}/candidates?limit=20&offset=0` 按 version 倒序分页（limit 1–100，offset 非负），返回 `{round, candidates, current, can_generate, total, limit, offset, has_more}`。round 包含 round_id、round_index、user_mode、user_content、selected_candidate_id、confirmed、discarded_at、created_at。候选元数据包含 candidate_id、version、revision、status、checkpoint、protocol_version、selected、finish_reason、error_code、can_select、can_resume。

`GET /group-sessions/{session_id}/rounds/{round_id}/candidates/{candidate_id}` 返回 `{round, candidate, current, can_generate, utterances, state_preview}`。utterances 结构同轮次历史；state_preview 明确携带 candidate_id 和成员的 persona_id、role_state、affection_score、current_mood，只表示该候选自身前缀的投影，不写入或替换 members[].state 起点。失败或未选中的候选也可查看，已确认/撤回轮次不可再操作。

current 为 `{group_revision, latest, active_operation, capabilities}`。latest 为空或 `{round_id, candidate_id, candidate_revision, confirmed}`，active_operation 为空或当前活动回执摘要；capabilities 为 can_send、can_regenerate、can_select、can_discard。生成服务不可用时 can_generate、can_send、can_regenerate 和候选 can_resume 为 false；短事务选择和撤回仍按当前状态判断。候选 can_resume 同时核对可靠前缀与提供方，旧失败候选不会伪造参数。以上 GET 均不返回调用参数、凭据、Prompt、reasoning、导演审计、知情行或原始状态增量。

`current.active_operation.speaking_persona_id` 在活动候选进入已调度的角色生成步骤时返回成员 ID。排队、等待下一次调度等阶段返回 `null`，操作结束后 `active_operation` 为空。整轮重生成期间以该操作自己的候选为准。

候选详情的 `state_preview.members` 每项包含 `persona_id`、`affection_score`、`current_mood`、`role_state`，并提供入群时的 `cognition_state`（文本或 null）及该候选可用的 `insights` 数组。每条认识为 `{kind, content, target_persona_id, target_name}`：kind 为 cognition/user/member，分别表示个人认识、对用户的看法和对指定成员的看法；仅 member 类型的目标字段有值。接口不返回原始证据引文或内部 ref。

好感、心情和角色状态按此前已确认所选轮次及目标候选的已保存发言重放，失败候选仅反映保存前缀。`insights` 与实际角色输入使用同一成员投影，受该候选冻结的结果上界、此前已确认所选轮次和成员归属约束；迟到提纯不回填旧候选，返回空数组也不表示所有后台任务都已完成。入群认知是起点，群内成长由 insights 单独表示。此查询面向操作者，不应将所有成员的认识拼接到单个角色输入中。

详情页的“当前采用状态”复用此 GET，只有返回的群版本、最新采用轮次、候选及候选 revision 与本页所见一致时显示；查看其他候选不覆盖该面板。无采用候选时引导查看入群起点，旧服务器缺少新字段时明确提示资料不可用，不从其他候选或本机缓存补出成长结果。Mock 继续明确拒绝候选操作与查询。

Mock 对这些新写操作、请求和候选查询明确报“不支持”，不伪造接受或恢复成功；旧管理和虚构轮次只读行为保留。

## 成员立绘

`GET /group-sessions/{session_id}/portraits` 返回 `{session_id, current, can_update, members}`。current 与轮次查询使用相同的版本快照；members 每项为 `{persona_id, portrait_id, image_path}`，无可用立绘时 portrait_id 为 null，image_path 回退角色头像。can_update 只在没有活动任务、没有正在生成的采用候选，且尚无轮次或最新采用轮次未确认时为 true；查看历史候选不授予修改权限。

`PUT /group-sessions/{session_id}/members/{persona_id}/portrait` 在会话锁和短写事务内修改一个成员的选择。portrait_id 必须显式给出：正整数引用该成员角色的现有立绘，null 表示头像。群版本与所见轮次、候选、revision 必须匹配；后三项同时为空或同时提供。不能使用单聊立绘选择接口操作群聊。

<!-- request-example: PUT /group-sessions/{session_id}/members/{persona_id}/portrait -->
```json
{
  "portrait_id": null,
  "expected_group_revision": 0,
  "observed_round_id": null,
  "observed_candidate_id": null,
  "observed_candidate_revision": null
}
```

成功返回 `{session_id, persona_id, portrait_id, group_revision}`。成员不属于本群返回 404，跨角色或已删除的立绘返回 422，版本变化、活动任务或已确认轮次返回 409。PUT 不派发模型，不包含 client_request_id；提交结果不确定时通过 GET 重新核对，不自动重发。相同旧版本重复 PUT 会被拒绝，不再次修改选择。

没有轮次时选择保存为群内成员的可变起步选择，不改写不可变的来源快照。新发送与整轮重生成冻结当前采用的全员选择到新候选；重生成失败保留原采用候选，显式续接沿用失败候选自己的快照。修改最新未确认采用候选只改变该候选，并递增群版本与候选 revision。切换候选恢复各自选择，撤回回到此前采用轮次，全部撤回后回到群内起步选择。

旧候选缺少立绘快照时使用不可变入群资料中的 portrait_base，不读取后来修改的起步选择。素材删除或归属不符时回退头像，不删除候选或改写原快照。轮次列表新增 portraits 数组，候选 state_preview.members 每项新增 portrait 对象，形状均与上述成员项相同；未升级服务器缺少这些字段时前端沿用头像。资源上传和管理继续使用角色立绘接口，Mock 明确拒绝群聊立绘查询和修改。

## 成员角色状态修正

场景、剧情时间、人物活动、短期意图、后续计划及情感关系的字段与长度限制见[单聊状态契约](SESSIONS.md#current-role-state)。群聊模型只更新自身，意图随成员状态返回。原卡新成员初始好感度为 50，快照入群沿用来源分数。计分规则同单聊。

`PUT /group-sessions/{session_id}/members/{persona_id}/role-state` 按所见 `expected_group_revision` 与当前采纳轮次/候选版本（`observed_round_id` / `observed_candidate_id` / `observed_candidate_revision`）校验后，手动修正该成员在本群的角色状态（支持传 `null` 清空对应字段；不修改只读的 `GroupPersonaOrigin.initial_state_json`）：

- 尚无轮次时：写入 `session_personas.role_state_base`，递增 `group_revision`。
- 最新轮次仍处于 `awaiting_confirmation` 且选定对应候选时：按合并后的 tombstone 补丁写入该候选的 `role_state_manual_json[persona_id]`，递增 `candidate.revision` 与 `group_revision`。
- 已确认轮次、存在运行中操作、版本冲突或字段非法时分别返回 409 / 422。返回 `{ session_id, persona_id, state, group_revision, candidate_revision }`。

<!-- request-example: PUT /group-sessions/{session_id}/members/{persona_id}/role-state -->
```json
{
  "patch": {
    "scene": "边境酒馆二楼",
    "characters": {
      "角色 A": {
        "posture": "靠在窗边"
      }
    }
  },
  "expected_group_revision": 0,
  "observed_round_id": null,
  "observed_candidate_id": null,
  "observed_candidate_revision": null
}
```

## 共同设定、成员暂离与动态增减

`PUT /group-sessions/{session_id}/shared-setting` 在运行中更新群聊共同设定或当前剧情备忘（最多 20000 字，去首尾空白后空白串归一为 `null`，拒绝未知字段）。仅更新 `sessions.shared_setting` 与 `updated_at`，不递增 `group_revision`，不改写各成员只读入群起点快照，仅影响后续新生成的导演与角色上下文；活动生成任务执行期间返回 409。返回 `{session_id, shared_setting, updated_at}`。

<!-- request-example: PUT /group-sessions/{session_id}/shared-setting -->
```json
{
  "shared_setting": "暴雪夜众人转移到山腰木屋"
}
```

`PUT /group-sessions/{session_id}/members/{persona_id}/mute` 切换在场成员暂离（静音）状态（`is_muted` 为严格布尔值，拒绝未知字段）。暂离成员仍保留在场与个人历史可见性，但被排除出导演 `eligible_persona_ids` 与 `response_sources`（同时在导演上下文带 `is_muted: true`）；全员暂离时，发送、重生成和仍需生成的续接返回 422。已调度的发言者暂离而其他人仍可发言时，续接返回 409。若候选已到 `checkpoint="finish"`，续接只做收尾，无需模型调用，跳过暂离检查。已退场成员返回 422，活动生成任务执行期间返回 409。返回 `{session_id, persona_id, is_muted, updated_at}`。

<!-- request-example: PUT /group-sessions/{session_id}/members/{persona_id}/mute -->
```json
{
  "is_muted": true
}
```

`POST /group-sessions/{session_id}/members` 在运行中邀请新角色加入群聊（上限 5 名在场成员，不支持再插入第 0 轮开场白）。支持 `origin.mode` 为 `card` 或 `single_snapshot`（单聊来源必须属于该角色卡且拒绝群聊 ID，否则返回 409/422）；单调分配新 `slot` 并递增 `group_revision`。若同角色仍在群内或已退场过，均返回 422（已退场角色请调用恢复归队接口）。成功后返回最新完整群聊详情（结构同 `GET /group-sessions/{session_id}`）。

<!-- request-example: POST /group-sessions/{session_id}/members -->
```json
{
  "character_id": 33,
  "origin": {
    "mode": "card"
  }
}
```

`POST /group-sessions/{session_id}/members/{persona_id}/leave` 将指定在场成员软退场（无需请求体）：设置 `left_at` 并清除 `is_muted`，保留全部历史发言、外键归属、记忆卡与关系印象，递增 `group_revision`；至少保留 2 名在场成员（不足时返回 422）。已退场成员不再参与新轮次可见性、调用快照、记忆提纯、立绘与角色状态修改，其群内本地记忆亦处于只读状态（编辑或删除返回 409）。返回最新完整群聊详情。

`POST /group-sessions/{session_id}/members/{persona_id}/restore` 将已软退场成员恢复归队（无需请求体）：清除 `left_at` 与 `is_muted`，保留原 `persona_id` 与群内累积记忆/印象并递增 `group_revision`；当前在场成员已满 5 人时返回 422。当前在场成员集合与失败候选冻结的集合不匹配时，候选不可续接（`can_resume=false`）。名单恢复后仍须通过检查点、版本和发言资格校验。返回最新完整群聊详情。

## 节奏、重命名、删除与错误

`PUT /group-sessions/{session_id}/pacing` 修改群聊软性聊天节奏档位（`concise` / `balanced` / `lively`，拒绝未知字段），返回 `{session_id, pacing, updated_at}`；活动任务执行期间返回 409，只影响后续新建候选而不改写已有候选冻结快照。

<!-- request-example: PUT /group-sessions/{session_id}/pacing -->
```json
{
  "pacing": "lively"
}
```

`PUT /group-sessions/{session_id}/title` 修改群聊标题（1–50 字，去首尾空白，拒绝未知字段），返回 `{session_id, title, updated_at}`；活动任务执行期间返回 409。

<!-- request-example: PUT /group-sessions/{session_id}/title -->
```json
{
  "title": "雪夜边境酒馆"
}
```

`POST /group-sessions/{session_id}/delete` 删除整个群聊，使用 POST 兼容移动端代理。无需 JSON 请求体，返回：

```json
{"deleted_session_id": 201, "members_deleted": 2, "local_memories_deleted": 0}
```

全部成员、快照和本地数据与 Outbox 清理登记同进同退。只回收本群向量与未被其他故事引用的音频，不修改来源单聊或角色素材。相关故事持锁时返回 409。被群聊引用的角色不能直接删除，须先处理群聊。

| 状态码 | 条件 |
| --- | --- |
| 403 | 缺失或错误的访问密钥 |
| 404 | 资源不存在，或轮次/候选/请求不属于路径群聊及轮次 |
| 409 | 类型不符、忙碌、版本过期、UUID 冲突，或目标状态不允许操作 |
| 422 | 请求结构、成员数、重复角色、文本长度或来源角色不匹配 |
| 503 | 生成运行权不可用；不表示此前已接受的请求可以重新创建 |

离线 Mock 只支持原卡起步的创建、列表、详情和删除；单聊来源快照明确报错，不伪造导入成功。Mock 不代表完整的并发、持久快照和资源回收规则。
