# 前端回归检查

在 `app-frontend/` 目录执行离线自动测试与类型检查：

```bash
npm test
npm run type-check
```

测试使用 Node.js 内置测试器与项目已有的 TypeScript 转译器，通过 `tests/helpers/load-ts.cjs` 在内存中加载实际 TypeScript 源码与 Vue/Pinia Store（以替身注入网络和平台存储接口，按需筛选条件编译块），不新增测试框架依赖，也不连接真实后端。

---

## 分类覆盖清单

### 1. 网络传输、流式缓冲与会话生命周期
- `stream.test.cjs`：H5/小程序跨字节 UTF-8、SSE 帧边界、错误与截断响应、取消请求与禁止重复 POST。
- `app-stream.test.cjs`：App renderjs/XHR 分块与收尾、HTTP/协议/网络错误、桥接实例隔离、取消与逻辑层终态去重。
- `chat-stream-buffer.test.cjs`：48 ms 定时器分块合并、立即刷新/丢弃、完成前尾字保留、最终候选覆盖及切故事/重置清理。
- `chat-request.test.cjs` & `generation-settings.test.cjs`：请求装配与采样参数（零值保留、空值省略）、模型偏好的故事与服务器隔离、配置等待与失败处理。
- `session-lifecycle.test.cjs` & `session-api.test.cjs`：历史请求乱序、分页失效、领域拆分与兼容导出，以及离线分支继承、候选和记忆筛选。
- `chat-mutations.test.cjs`：消息编辑、删除、候选切换在换故事/重置/切服后的成功与失败隔离、草稿保留与恢复轮询停止。
- `connection-lifecycle.test.cjs`：服务器地址保存逻辑、地址变化后同步清空聊天与人物状态，以及 `A→B→A` 切服后拒绝旧回调和作用域释放。

### 2. 共同群聊流程与复用界面
- `group-sessions.test.cjs`：群聊领域 API 路径/方法/参数、创建失败不重发、UUID 保留、2–5 人容量、共同设定与成员管理，Mock 原卡起步隔离与来源快照/生成明确拒绝。
- `group-round-flow.test.cjs`：实时 SSE 接力、App GET 桥接、流不可用时回退轮询、一次 POST 与 UUID 预存、404 只查询恢复、终态补刷、页面重建恢复、当前采用状态读取隔离与版本冻结（见 [群聊 M4 交接](../../docs/testing/group-chat/M4_ROUNDS_AND_RECOVERY.md)）。
- `group-round-status.test.cjs`：正常停止/资源暂停/失败前缀展示、旧响应与未知错误码兼容，以及 `VITE_GROUP_PREVIEW=true` 专用 H5 预览固定当前来源与只读拦截（见 [群聊 M3 联通验收](../../docs/testing/group-chat/M3_DIRECTOR.md)）。
- `group-pages.test.cjs`：群聊页面 composable 的重复提交保护、成员增删/重加、创建结果不确定、只读历史分页、首页混排入口与页面注册。
- `group-portraits.test.cjs`：成员立绘查询、素材分页失败重试、冻结版本一次 PUT、候选切换与跨成员/切服隔离。
- `group-chat-display.test.cjs` & `chat-group-shared.test.cjs`：群聊详情 setup、采用立绘与候选预览隔离、宽屏多立绘同台视图、旁观/节奏工具条与单/群聊共用组件边界。

### 3. 角色卡、立绘、记忆与交互细节
- `character-card.test.cjs` & `character-translation.test.cjs`：导入关闭/换卡旧响应隔离、字段替换与补充、开场原始索引、中文双语切换竞态与失败保留译文。
- `charx.test.cjs`：H5/微信文件选择与 20 MiB 前置校验、App 缺失选择器提示、认证上传、回执恢复、类型/引用/关键词筛选、缩略图增量缓存、设定与独立世界书同步选项，以及切服令牌隔离。
- `portraits.test.cjs` & `avatar-gallery.test.cjs`：多立绘路径/认证上传、写操作排队与切故事解锁隔离，以及画册作者筛选与按需 WebP 缩略图回退逻辑。
- `memory-graph-view.test.cjs` 覆盖手记日期、图谱布局、证据解析、时间筛选和实体更名后的焦点保留。
- `dashboard-ledger.test.cjs` 覆盖用量格式、趋势、历史窗口、Mock 筛选、单价缺失及缓存费用计算。
- `role-state.test.cjs`：单聊与群聊角色状态读取、手动校正与版本冲突保护。
- `memory-processing.test.cjs` & `memory-consolidation.test.cjs`：后台提纯只读轮询、重复提交保护、存量整理预览/逐组编辑/应用撤销及切换隔离。
- `chat-display.test.cjs`、`chat-drafts.test.cjs`、`chat-composer.test.cjs`、`chat-keyboard.test.cjs`：滚动置底阈值、长会话渲染窗口、暖羊皮等阅读主题偏好、未发草稿本机持久化、输入禁用态、Markdown 与原生键盘高度计算。
- `story-keepsakes.test.cjs`、`prompt-preview.test.cjs`、`lorebook-display.test.cjs`、`settings-draft.test.cjs`：本机回忆册收藏与角色配色隔离、Prompt 分段预览与来源定位、世界书展示与五分区设置页草稿差量。
- `confirm-dialog.test.cjs` 和 `theme-chrome.test.cjs` 检查确认弹窗的取消与重置、角色配色作用范围，以及不同平台的主题同步与回退。
- `entry-case.test.cjs`：校验入口文件与导入路径的精确大小写一致。

---

## 跨端构建与真机边界

离线测试不模拟完整的 uni-app 编译器或手机运行环境。修改跨端网络、流式传输、平台适配或共享 UI 后，需补充执行三端生产构建：

```bash
npm run build:h5
npx --no-install uni build -p app-plus
npm run build:mp-weixin
```

三端共用 `utils/chatStreamProtocol.ts` 解析 SSE 消息和终态；App 的 `ChatStreamBridge.vue` 通过 renderjs/XHR 接收字符文本并经 `ownerInstance.callMethod` 回传逻辑层，H5 与微信小程序使用字节解码器。构建通过不代替目标平台真机上的输入法键盘、文件选择、动图播放、分块回调与后台切服恢复验收。
