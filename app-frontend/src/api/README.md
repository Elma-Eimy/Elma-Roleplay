# API 模块约定

请求统一经过 `config.ts`，由它管理服务器地址、认证请求头、错误处理与 Mock 存储。

| 模块 | 职责 | 类型 | 离线实现 |
| --- | --- | --- | --- |
| `characters.ts` | 角色卡 CRUD、PNG/JSON 解析、头像上传与原图/缩略图 URL | `../types/characters.ts` | 内置 `config.ts` MockDB 分支 |
| `characterTranslations.ts` | 角色卡中文阅读缓存查询与在线翻译 | `../types/characterTranslation.ts` | 查询返回空缓存，翻译明确报错 |
| `charx.ts` | 有界角色包上传预览、缩略图分页、取消、回执恢复与幂等导入 | `../types/charx.ts` | 明确提示暂不支持，不伪造成功 |
| `portraits.ts` | 角色多立绘上传、管理与当前剧情节点的手动选择 | `../types/portraits.ts` | 明确提示暂不支持，不伪造成功 |
| `chat.ts` | 单聊同步/流式对话发送与 TTS 语音合成 | `../types/chat.ts` | 内置 MockDB 演示回复与关闭提示 |
| `chatStream.ts` | H5 与微信小程序底层 SSE 流传输接收（单聊 POST 流与群聊只读 GET 流） | `../types/chatStream.ts` | 仅在线流式传输，不直接走 Mock |
| `sessions.ts` | 单聊创建、列表、分支、详情、标题、删除与认知更新 | `../types/sessions.ts` | `mock/sessions.ts` |
| `messages.ts` | 历史分页、消息编辑/删除与候选切换 | `../types/messages.ts` | `mock/messages.ts` |
| `memories.ts` | 记忆提纯、列表筛选、单卡详情、关系图谱、角色概览、增删改与整理预览/审阅/应用/撤销 | `../types/memories.ts` | `mock/memories.ts`；模型整理与审阅明确不支持 |
| `prompts.ts` | 单聊提示词预览、分段估算与来源 | `../types/prompts.ts` | `mock/prompts.ts` |
| `roleStates.ts` | 单聊当前角色状态读取与携带版本的增量校正 | `../types/roleState.ts` | 明确提示暂不支持，不伪造成功 |
| `groupSessions.ts` | 共同设定、暂离、邀请、退场及归队、成员提示词预览、整轮操作、取消、请求与只读 SSE 流订阅、候选查询、立绘/状态校正、成员记忆与重命名/节奏设置 | `../types/groupSessions.ts` | `mock/groupSessions.ts`；支持原卡起步、标题、节奏、共同设定和动态成员管理，拒绝快照导入、生成、流订阅、恢复、候选操作、成员提示词预览、成员记忆和状态/立绘写入 |
| `lorebooks.ts` | 独立世界书导入、增删改查与角色绑定 | 模块内导出 | 内置 `config.ts` MockDB 分支 |
| `settings.ts` | 运行时模型配置与检索参数读取/热更新 | `../types/generation.ts` 与模块内导出 | 直接请求 `/utils/settings`，无独立 Mock |
| `dashboard.ts` | Token 与 Prompt Caching 账本聚合及近期调用查询 | `../types/dashboard.ts` | `mock/dashboard.ts` 演示账本 |

`sessions.ts` 为已有调用方保留消息、记忆、提示词函数及相关类型的兼容导出。新增代码直接从对应领域模块导入函数，从 `types/` 导入类型：

```ts
import { getSessionMemories } from "@/api/memories";
import type { MemoryChunk } from "@/types/memories";
```

`api/` 的领域模块负责请求路径、参数与 `USE_MOCK` 分流；`mock/` 只实现本地行为，不发 HTTP 请求。类型模块只依赖类型，不依赖 Store、组件或 Mock。角色记忆概览在离线模式下复用 `mock/sessions.ts` 的分页和 `mock/memories.ts` 的筛选，避免从 Mock 反向调用 HTTP 入口。

Mock 实现仅作本地离线演示，不视为后端所有业务规则的完整实现。接口契约见根目录 [API 总表](../../../API_TABLE.md)，回归范围见 [前端测试说明](../../tests/README.md)。

群聊数据使用独立类型与 Mock 存储集合，不混入单聊列表；创建、整轮生成与恢复写操作按每次调用发一次请求，不在此层轮询或自动重发，查询 UUID 按路径编码并保留会话与候选版本参数。页面层的只读 SSE 订阅、降级轮询、本机请求 ID 恢复与状态校验由 `composables/useGroupRoundFlow.ts` 协调，详见 [前端架构](../../../docs/architecture/FRONTEND.md)。
