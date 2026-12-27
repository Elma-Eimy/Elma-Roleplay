# 前端架构与职责

前端使用 Vue 3、uni-app、TypeScript 与 Pinia，面向 H5、App Plus 和微信小程序。环境与构建命令见 [前端说明](../../app-frontend/README.md)，接口拆分规则见 [API 模块约定](../../app-frontend/src/api/README.md)。

## 页面与请求链路

```text
src/main.ts + App.vue + pages.json
  └─ pages/ 页面
       ├─ components/ 展示与交互
       ├─ composables/ 可复用流程
       └─ store/ 跨组件状态与聊天请求生命周期
            └─ api/ 领域请求 → config.ts 连接与认证 → 后端
                         └─ mock/ 离线实现
```

这是职责导读，不是强制每个页面经过 Store：页面和 composable 也会直接调用领域 API。修改前沿实际导入和调用方确认数据流。

| 位置（相对 `app-frontend/src/`） | 职责与阅读入口 |
| --- | --- |
| `pages/` | `index/` 故事首页、`character/` 角色与档案、`chat/` 单聊、`group/` 共同群聊、`dashboard/` 用量总览、`settings/` 设置与世界书 |
| `components/` | `chat/` 对话组件、`character/` 导入与档案组件、`dashboard/` 用量图表和单价编辑、`common/` 通用 UI 和反馈（含首页、画册和档案共用的 `StoryLandscape.vue` 无图封面） |
| `composables/` | 导入、翻译、音频、记忆整理、状态与立绘选择等交互流程 |
| `store/` | `chatStore.ts` 管理消息和请求失效，`personaStore.ts` 管理角色与当前故事的人格状态，`chatSettingsStore.ts` 管理聊天设置 |
| `api/` 与 `types/` | 领域请求、连接和 Mock 分流；共享类型单独维护，新增调用直接从领域模块导入 |
| `utils/` | SSE 协议、解码、取消、Markdown、角色卡等工具 |
| `App.vue` 与 `uni.scss` | 全局基础样式与语义设计变量；页面专属样式留在对应页面 |
| `api/transports/` | App 流传输适配，配合 renderjs 桥接组件使用 |

## 用量总览与提示词预览

`pages/dashboard/index.vue` 维护时间窗口和筛选条件，通过 `api/dashboard.ts` 请求服务端聚合结果。`components/dashboard/` 展示趋势、分布、调用明细和模型单价。`utils/dashboardLedger.ts` 计算图表布局、时间游标和费用，价格按服务器保存在本机。计算规则见[用量总览](../features/USAGE_DASHBOARD.md)。

`PromptPreviewModal.vue` 由单聊和群聊成员预览共用。`utils/promptPreview.ts` 按编译器返回的来源定位消息片段，偏移按 Unicode 码点解释。预览使用当前组装结果，与总览读取的历史用量分开。

## 聊天界面与群聊成员

| 维护内容 | 共享组件与职责 |
| --- | --- |
| 顶栏、输入与滚动 | `ChatHeader.vue`、`ChatComposer.vue`、`ChatScrollShell.vue` 与 `useChatScroll.ts` 管理固定输入区和消息滚动。 |
| 消息与操作 | `ChatBubble.vue` 负责展示，`read-only` 禁用交互。`ChatThoughtBlock.vue` 负责思考折叠与计时，`ChatActionBar.vue` 承载单聊消息和群聊轮次操作。 |
| 排版与背景 | `utils/markdown.ts`、`chatBubble.css` 和 `chatMessage.css` 处理正文。`ChatSceneBackground.vue`、`ChatPortraitStage.vue`、`ChatReadingPreferences.vue` 与 `chatTheme.css` 处理立绘、字号、行距和主题。 |
| 侧栏 | `SingleChatDrawer.vue` 和 `GroupChatDrawer.vue` 共用 `ChatDrawer.vue` 与 `chatDrawer.css`，分别接入单聊与群聊操作。 |
| 草稿、重命名与头像 | `utils/chatDrafts.ts` 按服务器与会话保存草稿。重命名共用 `RenameSessionModal.vue`，缩略图回退由 `AvatarImage.vue` 和 `utils/avatarImage.ts` 协调。 |

成员管理由 `GroupChatDrawer.vue` 和 `pages/group/detail.vue` 发起，`useGroupSessions.ts` 负责共同设定、暂离、邀请、退场和归队请求。`utils/groupDetailView.ts` 对在场成员筛选后再选择最多三人同台，历史发言仍按 Persona ID 关联退场成员。

群聊详情由 `pages/group/detail.vue` 和 `detail.css` 组织。`GroupRoundList.vue`、`GroupRoundWaiting.vue` 负责已采用内容、草稿和等待提示，`GroupUtterances.vue` 按 Persona 匹配头像并渲染发言。发送后先展示本地占位，轮次落库后允许提前输入下一条草稿。页面通过 `roundSyncStamp` 判断是否刷新轮次，后台进度查询不会反复切换整页加载状态。

重新生成时，页面暂时隐藏旧发言，原位展示 `pending_candidate`。暂停或失败后可以切换查看草稿和已采用版本。`GroupCandidateModal.vue` 打开时优先预览当前采用的候选，预览不改变立绘背景。采用或续接请求被接受后关闭弹窗。

`GroupMemberStates.vue` 用于候选弹窗（`GroupCandidateModal.vue`）内的成员状态与成长预览，不发起请求；群聊详情的当前采用状态直接在 `GroupChatDrawer.vue` 中通过 `ChatDrawer` 与 `RoleStatePanel` 展示。`useGroupRoundFlow.loadAdoptedState()` 独立保存当前采用状态，按群版本、最新轮次/候选及 revision 校验读取结果；选择或确认变化、处理操作、离页和切服使旧数据与在途读取失效。读取不改变采用选择、不派发模型，也不影响原有候选预览。

`useGroupPortraits.ts` 管理成员立绘查询、素材分页与一次性选择写入，复用群聊详情的页面/服务器代际。写入时暂停旧轮次视图并阻止聊天写操作，结束后通过 GET 重读；不自动重发 PUT，也不调用单聊选择接口。轮次发言和候选状态展示各自快照中的图像，缺失素材及旧响应回退头像。上传和素材管理仍由角色档案负责。

## 流式聊天与会话隔离

群聊通过 `useGroupSessionDetail` 向轮次流程注入模型参数读取函数，复用 `chatSettingsStore` 的故事偏好和 `GenerationSettingsSheet.vue`。只有发送与重生成解析点击时的模型选择；等待期间仍由原流程占用提交状态并检查页面代际，未接受的请求不登记恢复 UUID。续接继续使用后端冻结参数。`useChatScroll` 共用于单聊和群聊，按原生 `height` 或 H5 可见视口计算键盘占位；群聊 App 页面也配置 `adjustResize`。

普通发送从 `store/chatStore.ts` 调用 `api/chat.ts`。H5 与小程序接收逻辑见 `api/chatStream.ts`；App 经 `composables/useChatStreamBridge.ts`、`components/chat/ChatStreamBridge.vue` 与 `api/transports/appStream.ts` 接入。三端共用 `utils/chatStreamProtocol.ts` 解释 SSE 事件和终态。

发送与重新生成在模型配置加载完成、会话上下文校验后，通过 `utils/chatRequest.ts` 的 `buildChatRequest()` 统一装配模型、昵称和采样参数（同时复用于候选切换与删除回退的 `applyCandidateSnapshot()`、`findLatestPersistedMessageId()` 及 App 请求构造 `createAppStreamRequest()`）；重新生成与正常发送共享 `chatStore.ts` 的内部生成派发流程，消息占位、候选恢复与传输生命周期仍由 Store 协调。

`utils/chatStreamBuffer.ts` 按实例暂存正文和思考分块，共用 48 ms 刷新定时器，并提供立即刷新与丢弃操作。Store 校验占位消息后追加分块，通过回调更新消息；完成前立即刷新，失效、失败、恢复历史或建立新占位时按原流程丢弃暂存内容。缓冲工具不决定消息归属或生成终态。

`chatStore.ts` 使用会话版本和取消对象使旧请求失效。切换故事、退出页面或恢复流时，必须检查迟到的历史响应、流回调和终态能否覆盖当前故事。不要通过重复发送聊天 POST 恢复接收。后端断连后的持久化行为见 [后端架构](BACKEND.md#后台任务)。

编辑、删除和候选切换在发起时捕获故事、会话代际与服务器地址，成功和失败回写均校验上下文。它们返回 `success`、`error` 或 `stale`，迟到结果不修改消息、人格或新任务的加载状态；当前修改失败通过调用方反馈，不使用会终止加载的流错误收尾。

编辑草稿由 `useChatMessageActions` 管理独立版本，只在成功且编辑目标仍匹配时关闭。保存失败保留草稿并显示错误，保存中阻止重复提交；取消、切故事或退出后，旧保存不能关闭新编辑框或清除其忙碌状态。

`useAudioPlayer` 在合成和下载回调中核对播放请求、服务器、消息 ID 与原文。编辑成功时，`chatStore` 停止该消息的语音，更新气泡和对应候选的正文，清空旧音频路径。重新播放、切换候选或会话后，旧请求不能覆盖新音频或触发播放。合成成功后同步更新对应候选，切回时可直接使用新音频。

`api/config.ts` 只有在新服务器地址保存成功且变化时，通过 `utils/connectionEvents.ts` 同步通知活动 Store 和编辑流程。聊天与人物状态重置，页面清空旧故事上下文，恢复轮询停止继续查询；需重新选择新服务器的故事，不复用同号故事。相同地址或保存失败不重置。订阅随对应 Store 或组件作用域释放，旧请求即使在 A→B→A 后返回也不能恢复旧上下文。这些操作停止本地接收和回写，不撤销已经发往后端的写入或后台生成。

## 群聊请求与恢复

`useGroupRoundFlow.ts` 以已提交的请求 ID 订阅只读 GET 事件流。H5 与小程序经 `api/groupSessions.ts` 调用 `receiveGroupStream`，App 通过 `ChatStreamBridge.vue` 发起 GET。三端共用 `chatStreamProtocol.ts` 解析事件。实时正文和思考分块由 `chatStreamBuffer.ts` 缓冲，按轮次、候选及发言顺序区分。收到保存事件后切换到完整发言，中止时丢弃未保存片段。流不可用时改查原请求回执，终态再刷新历史。

`pages/group/` 提供群聊列表、创建和详情页面；故事首页通过 `utils/homeStories.ts` 将单聊与群聊按最近活动混排，取最新一条作为封面，其余按前三条和更早记录分组，并通过右上角 `+` 菜单跳转到 `/pages/group/create` 发起群聊（`pages/group/index.vue` 保留独立列表视图）。`composables/useGroupSessions.ts` 管理分页、成员来源、提交与删除；页面只负责展示和导航，不进入单聊聊天 Store。类型与请求分别位于 `types/groupSessions.ts` 和 `api/groupSessions.ts`。

详情页的 GroupRound/GroupUtterance 类型保留作者 Persona ID 和轮内 sequence，界面通过成员位置区分同名角色。按整轮加载，保留失败前缀；刷新/翻页错误保留已有内容并重试原页。详情、历史读取各用请求版本，切故事、切服、离页或删除后失效，历史响应不能回填新目标。Mock 从独立的 `groupRounds` 集合读取虚构轮次，不模拟生成。

详情刷新期间阻止轮次翻页；详情请求结束并解除忙碌后再读取轮次首页，避免翻页占用历史读取忙碌状态而跳过首页刷新。轮次刷新、重试和翻页的界面反馈同时遵守详情忙碌状态。

`utils/groupRounds.ts` 负责候选状态和停止提示，缺少新增字段的旧响应仍可阅读，未知失败码不直接显示。专用 H5 构建 `VITE_GROUP_PREVIEW=true` 由 Vite 注入标记和构建常量；`api/config.ts` 只在该构建中固定当前页面来源、忽略已存地址/密钥并拒绝写请求。普通构建和 App/小程序继续使用原连接配置。

`api/groupSessions.ts` 与 `types/groupSessions.ts` 提供发送（含 `observe` 旁观模式）、重生成、续接、选择、撤回、取消任务、标题重命名、聊天节奏档位、成员立绘、成员状态手动校正、成员 Prompt 预览、群内记忆读取与局部编辑/软删除，以及请求/候选查询；每次写调用只发一次请求，不在 API 层轮询或自动重发。查询 UUID 按路径编码，current、操作 revision 与候选 revision 分开表达；旧 rounds 响应继续兼容。共同设定和成员管理也使用群聊专用接口。各操作的离线支持范围见 [API 模块约定](../../app-frontend/src/api/README.md)。

`composables/useGroupRoundFlow.ts` 管理整轮读取、候选预览、一次 POST 与 GET 恢复，详情 composable 提供页面作用域和删除互斥。请求 ID 和原群版本在发送前按服务器与群聊写入 uni 存储。发送、主动核对及清理记录前复查存储中的请求 ID，发现其他页面的新请求时保留记录并转入 GET 恢复。查询错误停止轮询并保留待确认状态，返回页面先恢复请求或服务端活动任务。查询 404 后，操作者可另行调用 `resolve` 核对。只有终态补刷成功或确认未受理且已读取更新版本时才解除等待。较旧会话版本及同候选或操作的旧版本快照不能倒退当前状态。

主历史另记已展示的会话与所选候选版本，候选查询或翻页不能替代看到新选择的正文；版本不一致时禁用写操作并提示刷新首页。恢复的后续读取逐次检查原页面与预览版本，不跨页面发起新请求或抢回用户新选预览。删除等待主历史及本机恢复记录读取成功；明确拒绝的请求在清理失败时保留拒绝标记，可以重试本机清理，不再查询未接受 UUID。

群聊流程使用页内版本、活动状态和服务器地址校验回写，订阅 `connectionEvents`，在 onHide/onUnload 及作用域销毁时失效。列表、角色和来源读取各自管理请求版本；创建固定点击时的参数快照，结果不确定时转为先查列表。详情切服后清空目标，不自动读取新服务器的同号故事。删除确认和返回结果均校验原页面与对象版本。该隔离不取消已经发给后端的事务；轮次操作通过持久 UUID 回执恢复，创建与删除保留各自的结果不确定反馈。

## 接口与平台边界

单聊记忆库由 `MemoryManagerModal.vue` 协调手记、图谱和整理视图。首次打开详情或图谱时挂载 `MemoryGraphPanel.vue`，同一故事内共享图谱数据并保留浏览状态。`MemoryGraphOverview.vue` 展示全景，布局与关系筛选在 `utils/memoryGraphView.ts`。`MemoryDetailPanel.vue` 按会话和卡片 ID 独立读取来源，成员记忆不走单聊详情接口。

`chatSettingsStore.ts` 维护本机季节与动效偏好，自动模式通过 `chatDisplay.ts` 按设备月份选择季节。`SeasonScene.vue` 在公共背景和非立绘聊天页展示四季装饰，并响应系统减少动态效果设置。

`useStoryKeepsakes.ts` 管理本机收藏快照与角色配色，首页和画册读取角色配色。`StoryKeepsakeSheet.vue` 通过 `useKeepsakeReader` 在当前故事的搜索结果中翻页与随机选取。阅读文本与首页摘录共用 `storyReadingText`，原始快照保持不变。收藏键包含服务器与故事 ID，配色键包含服务器与角色 ID；换故事或服务器关闭面板并清理当前视图，不继承其他故事的收藏。写入失败保留旧值并反馈，不调用后端或进入记忆检索链路。

服务器地址、`X-API-Key` 与通用请求由 `api/config.ts` 管理。接口变更要同时核对领域 API、`types/`、调用方及对应 Mock；有些功能在 Mock 下明确不支持，不能用离线行为推断后端完整规则。

跨端能力沿用 uni-app 条件编译和现有适配。浏览器的 `fetch`、DOM 与文件能力不能直接推广到 App 和小程序。UI 复用语义变量与通用反馈，保留安全区和减少动画适配。

回归入口见 [前端测试说明](../../app-frontend/tests/README.md)。逻辑变更运行离线测试与类型检查；网络、流式、平台或共享 UI 变更按影响执行三个目标平台构建，真机行为另行验收。

初评发现、已完成的边界修复和后续拆分原则见 [生命周期评估](../plans/CHAT_LIFECYCLE_REVIEW.md)。纯请求装配与候选快照同步已抽离至 `utils/chatRequest.ts`，其余流式状态与传输生命周期仍保留在 `chatStore.ts`。

群聊成员状态与消息展示复用 `ChatDrawer`（通过 `GroupChatDrawer.vue` 组合成员切换、成员 `RoleStatePanel`、`GroupPortraitPicker.vue` 与聊天节奏控制；单聊通过 `SingleChatDrawer.vue` 组合可写能力）、`AffectionMeter`、`RoleStatePanel`、`ChatBubble`、`ChatActionBar` 和 `MemoryManagerModal`。其中在场成员的角色状态校正（`updateGroupMemberRoleState`）和群内本地有效记忆的编辑/软删除（`updateGroupMemberMemory` / `deleteGroupMemberMemory`）通过 `groupSessions` 专用接口接入并受并发与版本校验保护；退场成员记忆、入群继承快照、历史原卡以及新增记忆/存量整理在群聊保持只读或关闭，群聊仍禁止调用单聊 Store 写能力、TTS 或单聊记忆写接口。
