# Weavien 2.0 第一阶段架构审查

审查日期：2026-11-05

本报告只描述当前源码和本次实际运行的测试能够证明的能力。它不把规划文档、历史变更记录或测试名称当作实现证据，也不声称 Windows GUI 已通过验收。

## 1. 审查范围与结论

当前仓库已经有一个可复用的 `PluginRuntime`、统一的 `PluginManifest` / `PluginContributions`、受限的文档能力、Revision 绑定、Proposal/作者确认链路、Host Workspace 文件服务、本地 AI Provider 抽象和只读 Agent Tool 原型。

但“JS + Python 双语言插件体系”尚未实现。现有 `PluginRuntime` 实际运行可信的进程内 Python `Plugin` 回调；浏览器侧只消费 Python Runtime 发布的 contribution 快照，并没有 JS 插件安装/激活契约。Daily Workbench 是独立 JS 模块，但仍由 `js/main.js` 直接初始化，没有 Manifest、Runtime 身份、用户启停或完整清理，因此尚未完成插件化。

第一批标准 Tools 中，只有 `knowledge.search` 已以 `AgentTool` 注册。`text.continue`、`text.rewrite`、`text.expand`、`text.summarize`、`text.outline`、`text.proofread` 和 `document.analyze` 均未注册；其中多项业务能力已存在于 AI 模板/任务服务，应该做薄适配而不是重写生成逻辑。

## 2. 真实调用关系

### 2.1 插件与 Shell contribution

```text
app.py: build_application()
  -> WeavienKernel
     -> ProductKernel
     -> PluginRuntime（唯一生命周期/权限/贡献所有者）
  -> install_many(plugin_specs)
  -> activate(plugin id)
     -> PluginContext.register_*
     -> PluginRuntime._contributions / ContentRegistry
  -> DocumentProtocolAPI(product_extensions=kernel.plugins)
     -> product_shell_snapshot / product_plugin_set_enabled
     -> DocumentProtocolClient
     -> js/main.js: watchContributions()
     -> Shell 启停 panel/renderer/integration 的既有实现
```

`PluginRuntime` 已实现 Manifest 校验、依赖检查、批量安装回退、激活回退、依赖者优先停用、贡献 cleanup、dispose、持久化用户启停和 generation 快照。Panel/renderer 只是 JSON 描述符；Runtime 不加载任意浏览器代码。

### 2.2 Agent Tool

```text
Python Plugin.activate(context)
  -> context.register_tool(id, AgentTool)
  -> PluginRuntime tools contribution
  -> 路径 A：DocumentProtocolAPI.product_tool_list/product_tool_run
       （浏览器仅允许只读、受限权限、活动文档绑定）
  -> 路径 B：RuntimeBridge.bind_readonly_agent()
       -> AgentRunner 发现允许的检索工具
       -> AIService.complete_with_tools()
       -> PluginRuntime.invoke_tool()
```

`invoke_tool()` 当前提供基础 JSON 参数校验、权限检查、side-effect 确认门、document/revision 前后校验、async timeout 和结构化普通异常。它没有跨请求的标准 invocation ID、外部取消入口、统一执行状态或持久执行日志。同步 handler 也不能被 timeout 抢占；`product_tool_run` 使用一次性 `asyncio.run()`，不是可取消任务宿主。

现有 `AgentRunner` 只向模型暴露 notes/knowledge 检索白名单，并明确不写文档。它不是通用 Agent 执行平台。

### 2.3 文档、Revision 与 Proposal

```text
CM6 EditorClient
  -> WorkingJournal / DocumentProtocolClient
  -> DocumentProtocolAPI
  -> DocumentWorkspace（Markdown Source 唯一持久化内容源）

Plugin DocumentCapability
  -> read_document/create_context
  -> ProductKernel.create_context(documentId + revision + metadataRevision)
  -> create_proposal()
  -> 可信 Interface confirm()
  -> prepare_apply() 返回 CommitRequest
  -> Editor Adapter / CM6 transaction
  -> WorkingJournal 提交到 DocumentWorkspace
```

`DocumentCapability` 不暴露 Store、Editor 或 apply 方法；停用插件时会撤销 capability 并清理其 Context/Proposal。Product Proposal 链路具备 Revision、metadata Revision、活动文档和一次性作者确认校验。

同时，当前 AI 面板还有一条浏览器侧 Proposal 校验路径：结果绑定打开时的 document/revision/range，用户预览确认后通过 `editor.applyChanges()` 进入 CM6。后续标准写作 Tools 必须复用这些既有边界，不能让 Tool handler 直接写 Source。

### 2.4 Workspace 文件操作

```text
JS workspace_files_panel
  -> Host runtime client
  -> NativeShellAPI 或 DirectShellAPI
  -> RuntimeBridge.workspace_operation()
  -> runtime.files workspace_create/rename/move/trash
```

现有文件服务会把操作限制在已选择的 Workspace 内，删除使用系统回收站；Shell 对 move/trash 有 `window.confirm()`。但确认只存在于当前 UI 调用点，Host bridge 的 mutation API 本身没有可信确认令牌。插件 `PluginContext` 也没有文件 mutation capability，只有受限的文档/工作区快照读取。因此 Python Worker 不能直接复用一个已完成的、带授权令牌的 Workspace mutation 插件 API；该授权边界仍需设计。

### 2.5 本地 AI

```text
RuntimeBridge.ai_stream_task()
  -> AIService.task_messages()/stream_task()
  -> ProviderRegistry
     -> llama.cpp in-process provider
     -> local-server provider
     -> OpenAI-compatible provider
  -> ai:stream started/delta/done/error/cancelled
```

AI Provider 契约已有 stream、tool calling、cancel、capabilities 和 shutdown。RuntimeBridge 为 AI 流生成 request ID、维护取消 Event、发布终态事件，并在完成后移除记录。此机制可以作为统一 Tool 执行契约的参考，但目前与 `PluginRuntime.invoke_tool()` 是两条不同的调用/取消/错误模型。

### 2.6 Daily Workbench

```text
index.html + css/daily_workbench.css（静态 Shell 资源）
  -> js/main.js 直接 import setupDailyWorkbench
  -> bootstrap() 直接调用 setupDailyWorkbench(...)
  -> HostRuntime settings/workspace_snapshot/read_markdown_text/ai_stream_task
  -> DocumentProtocol product command knowledge.discover_related
  -> 既有 openDocument()/Editor 定位源文档
```

它遵守只读原则：不调用保存正文或 Editor mutation；打开文档复用既有 DocumentProtocol/Editor 流；知识发现复用 RAG plugin command；AI 简报复用本地 AI stream。但是它没有 Runtime plugin 身份和 contribution，不能通过插件管理启停；返回 handle 没有 `dispose()`；绑定的 DOM listener 没有统一解绑；`pagehide` 也没有清理 Daily handle。直接桥接 bundle 目前包含 Daily 代码和 DOM，说明该模式能打包现状，不等于插件生命周期已经成立。

## 3. 功能状态矩阵

| 能力 | 状态 | 源码事实 |
|---|---|---|
| 单一 PluginRuntime | 已实现 | `WeavienKernel.plugins` 是组合根使用的生命周期与贡献入口 |
| Manifest / Contributions / permissions | 已实现 | API v1；commands/panels/renderers/services/integrations/tools；基础校验 |
| 安装、激活、停用、清理、dispose | 已实现 | 含依赖顺序、失败回退和 user toggle；仅可信进程内 Python callback |
| ContentRegistry / FormatParserRouter 复用 | 已实现 | Markdown/Org 与产品插件共用 Runtime；解析路由未重建 |
| 浏览器 contribution 同步 | 已实现 | Shell snapshot + generation watcher；不是 JS 代码加载器 |
| JS 插件标准 | 未实现 | 没有 JS Manifest loader、JS activate/deactivate adapter 或资源归属契约 |
| Python 插件标准 | 部分实现 | 有同一 Manifest/生命周期，但仅进程内可信 Python，不是独立 Worker/受控 IPC |
| Daily Workbench 插件化 | 未实现 | 模块化但由 `main.js` 直接初始化；无 Manifest/toggle/dispose |
| DocumentContext / Revision | 已实现 | Context、Tool 和 Proposal 均有相应 Revision 守卫 |
| Proposal / 作者确认 / 撤销 | 已实现 | Product Proposal + CM6 apply/undo；AI Shell 另有范围校验和预览确认 |
| Workspace 文件 API | 部分实现 | 路径约束、回收站、Shell 确认存在；缺可信授权令牌和插件 mutation capability |
| 本地模型接口 | 已实现 | Provider registry、stream、cancel、capabilities、tool calling |
| 标准 Tool discovery | 部分实现 | 可列 active tool ID/owner；没有完整公共 schema/版本/结果描述 |
| 标准 Tool invocation | 部分实现 | 参数、权限、绑定、timeout、错误已具雏形；结果/取消/日志未统一 |
| `knowledge.search` | 已实现 | RAG plugin 注册只读 AgentTool |
| 七个 text/document 标准 Tool | 未实现 | 业务模板多已存在，但没有对应 AgentTool 注册 |
| 通用 Agent 授权 | 部分实现 | 可信 host 固定只读 grants；没有用户授权对象/审计记录 |
| Tool 执行日志 | 未实现 | 只有常规 Python logging/AI stream 事件，没有统一 invocation log |
| MCP 接口 | 未实现 | 当前没有 MCP server/adapter；应等待稳定 Tools Registry 契约 |
| 任意模型生成 Python 执行 | 未实现且应保持禁止 | AgentRunner 只调用白名单 Tool，不执行生成代码 |

## 4. 与目标之间的具体缺失项

### P1：Daily Workbench

1. 新增 Daily 的 `PluginManifest` 和 panel contribution，仍由现有 `PluginRuntime` 安装/启停。
2. Shell 根据 contribution 激活/停用现有 Daily JS controller；不要新建 JS PluginManager。
3. `setupDailyWorkbench()` 必须返回幂等 `dispose()`，统一解绑静态 DOM listener、取消自己的 AI request、移除 AI stream listener，并阻止未完成 refresh 在停用后更新 UI。
4. 停用时隐藏/复位面板但不删除用户日状态；重新启用应可重新绑定。
5. 更新直接桥接 bundle，并同时验证 HTTP client 与 direct bridge contribution watcher。
6. 明确 Daily HTML/CSS/JS 的资源归属和 PyInstaller/bridge 构建检查。

### P2：双语言标准

1. 保留 `PluginRuntime` 作为身份、权限、状态和贡献唯一权威，在它下面增加 executor/adapter 抽象，而不是第二套 Manager。
2. Manifest 需要声明 entry/runtime（内置 Python callback、受控 Python worker、内置 JS shell adapter）；现有内置插件需保持兼容默认值。
3. Python Worker 需要固定启动协议、握手/API version、每插件独立进程、长度受限的 JSON IPC、请求 ID、取消、超时、崩溃回收和 stderr 日志边界。
4. Worker 只接收 capability RPC，不接收 Store/Workspace 路径对象；文件和文档操作必须回到 Host 的现有接口。
5. JS 侧只允许宿主已知 adapter/资源映射；当前架构没有安全的第三方任意 JS/HTML 注入能力，本阶段不应顺带开放。

### P3：统一 Tools

1. 将 tool descriptor 扩展为可序列化的版本化 schema：id、owner、name、description、inputSchema、outputSchema、permissions、sideEffects、binding、execution mode。
2. 统一 invocation envelope：invocationId、toolId、arguments、document binding、authorization、deadline/cancel token。
3. 统一结果：`ok/result` 与稳定的 error code/message/details/retryable/cancelled/timedOut；避免当前 AI stream、Plugin tool 和 command 各自使用不同形状。
4. 增加 active invocation registry、显式 cancel API 和有界执行日志；同步进程内 handler 只能合作式取消，Worker 才能在超时后终止。
5. 用薄 handler 映射现有 AI 模板：continue、formal rewrite、expand、summary、official outline/通用 outline、proofread；结果只生成建议/Proposal 数据，不直接 apply。
6. `document.analyze` 复用 DocumentContext、现有 review/统计/结构服务；先明确输出是分析结果还是 ReviewResult，不能暗含写入。
7. 保留现有 `knowledge.search` 实现和 ID，通过兼容适配补 output schema，不复制 RAG。

### P4：Agent / MCP 预留

稳定接口应先覆盖 discover、invoke、inspect、cancel、log 和 authorization。MCP 以后只做 Tools Registry 的传输适配器，不直接访问 PluginRuntime 内部表、DocumentStore 或 Workspace filesystem service。

## 5. 建议实施批次

1. **批次 A：Daily 生命周期闭环。** 增加 Python Manifest/panel contribution、Shell adapter、dispose、启停和 direct bridge 定向测试。该批次不碰 Tool/Python Worker。
2. **批次 B：Tools v1 契约。** 先定义兼容 descriptor/result/invocation/cancel/log，再迁移现有 AgentTool 调用；保留旧字段和 `product_tool_run` 兼容入口。
3. **批次 C：首批标准 Tools。** 复用 AIService/PromptTemplateManager、ProductKernel Proposal 和 RAG，逐个增加定向测试。
4. **批次 D：Python Worker executor。** 在同一 Runtime 下接入独立进程，先做无文件权限的示例插件及崩溃/取消/超时测试。
5. **批次 E：文档、打包和扁平 ZIP。** 更新插件开发文档，构建 bridge assets，执行完整回归和 Windows bundle 静态验证；GUI 点按需另行真实验收。

## 6. 本次真实验证

运行环境：Python 3.14.6，Node v26.7.0。

执行：

```text
python -m pytest -q \
  tests/test_plugin_contract_cleanup.py \
  tests/test_daily_workbench_contract.py \
  tests/test_architecture11.py \
  tests/test_direct_bridge.py \
  tests/test_runtime_stream_cancel_contract.py \
  tests/test_workspace_file_operations.py \
  tests/test_note_agent_skills.py \
  tests/test_rag_knowledge_plugin.py
```

结果：41 passed。

执行：

```text
node --test tests/daily_workbench.test.cjs tests/direct_bridge_client.test.cjs
```

结果：19 passed，0 failed。

这些测试证明当前插件清理、Daily 行为、Direct bridge 协议、AI stream 取消、Workspace 文件约束和只读 Agent/RAG 合约的现有基线通过；不证明待新增的 Daily 插件生命周期、双语言 Worker、统一 Tools 或 Windows GUI 已实现。

## 7. 未验证与基线限制

- 当前终端找不到 `git` 可执行文件，无法用 `git status` 记录工作树是否已有用户修改，也未创建 Git tag/commit。
- 未运行完整 Python/Node 回归、PyInstaller 构建或 Windows bundle verifier。
- 未启动 pywebview、未进行 Windows GUI 点按、模型下载/加载、真实 GGUF 推理或外部 Provider 联调。
- 未重建 `public/bridge`；本次没有运行时代码变化，不需要刷新 bundle。
- 尚未生成最终扁平源码 ZIP；应在所有实施批次与完整验证之后生成。

