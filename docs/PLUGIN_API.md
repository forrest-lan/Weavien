# Weavien Plugin API v1（Preview 2 / Cleanup 9 当前能力）

本文只描述当前已实现的公开插件能力。`PluginRuntime` 是进程内契约隔离层，不是恶意 Python 代码沙箱。

## Manifest 与生命周期

`ExtensionManifest` 声明 `id`、`version`、`name`、`type`、`api_version=1`、`requires`、`contributes`、`permissions` 和可选 `settings` JSON schema。贡献类型为 commands、panels、renderers、services、integrations、tools。运行时支持原子批量安装、依赖排序、循环拒绝、重复激活保护、失败回滚、依赖优先停用，以及 install / activate / deactivate / dispose。所有注册资源在停用或卸载时由其所有者清理。

## ExtensionContext

- `documents.read_document(id)`：返回脱离内部 Store 的只读 `Document`。
- `documents.create_context(...)` 与 `documents.create_proposal(...)`：只生成 revision 绑定提案，插件没有确认和应用权限。
- `register_command/panel/renderer/service/integration/tool(id, value)`：ID 必须在 Manifest 中声明且获得对应权限。
- `subscribe(event, listener)`：支持 `document.activated`、`document.changed`、`document.closed`；载荷含 documentId、revision、metadataRevision，停用时自动退订。
- `settings.get()` / `settings.update(values)`：按插件 ID 隔离，合并默认值，更新前做基础 schema 校验；无效数据不写入。

## Agent Tool

`AgentTool` 包含 id、name、description、parameters、handler、permissions、side_effects。`invoke_tool` 执行参数 schema、调用方 capability、Document/revision 和副作用确认校验；支持 async、取消与超时，并把普通工具异常变成结构化错误。当前内置工具 `document.statistics` 由 `weavien.document-tools` 提供，复用只读统计实现，不写 Source。HTTP 协议提供 `product_tool_list` 和 `product_tool_run`。

## UI Panel

Panel 是注册时复制的可序列化描述符，通过 Shell 的 `product_shell_snapshot` 公共扩展位发布；停用即撤销。描述符不能携带 Store、Editor View 或 DOM 引用。可选开发示例 `example.document-insights.panel` 声明活动文档上下文和统计命令，但默认发布不会激活演示插件。

## 非公开/未来计划

内部 Store、事务、CodeMirror View、注册表对象不是插件 API。Manifest schema 目前仅做基础类型校验；工具 schema 目前支持 object/properties/required/additionalProperties 与基础 JSON 类型。无人监督 Source 写入、第三方代码沙箱和新模型提供商不在 RC2.3 范围。

## RC2.3 验证后的补充接口与边界

- `context.documents.workspace()` / `active_document_id()`：须授予 `workspace.read`，返回与 Store 脱离的 Workspace 快照或活动 ID。
- `context.settings.get()` / `update({...})`：插件专属设置保存在应用用户数据目录 `plugin-settings.json`，不加入发布包；schema 当前只进行基础类型校验。
- Shell 公开的声明式 Panel 当前支持 `surface: 'sidebar'`、`context: 'activeDocument'`、`command: '<已注册命令>'`；UI 自动创建侧栏页签、执行命令、安全填充文本、随文档切换刷新、停用时撤销。其他 Panel 类型并非任意 DOM 插件的承诺。
- `product_tool_list` / `product_tool_run` 浏览器接口**只允许运行只读工具**，并由服务端授予 `document.read`（浏览器传入的 `grants` 和 `confirmed` 不可信），要求当前文档 ID 和 Source Revision 匹配。涉及其他权限或副作用的工具必须由未来可信 Agent Host 负责，并经过真实作者授权；目前不提供浏览器自确认入口。
- Agent Tool 契约当前允许独立命令调用；**此处描述的是 RC2.3 的历史状态**；自 RC2.4 起已接入只读 Agent Tool Calling 预览，见下文；它仍不是允许任意读写或完全自主执行的 Agent。
- 插件事件监听错误与文档提交隔离，不得使已经写入的 Source 误报提交失败。

> 本阶段通过单元与协议测试。Windows GUI 人工视觉、IME 等仍需本机验收后才能考虑冻结公开 API。

## RC2.4 只读 Agent 工具调用（已在后续版本保留）

AI 面板的 **「工具」** 操作使用已激活插件所注册的只读 `AgentTool`。受信任的 Runtime 固定授予 `document.read`，忽略模型/浏览器试图提升的权限；只给模型列出 `side_effects=False`、权限仅包含 `document.read` 的工具。调用前后校验活动文档 `documentId + sourceRevision`，并限制调用轮数和输出长度。运行完成后**仅显示文字**，不创建 Proposal、不显示替换/插入按钮。

支持 llama.cpp 原生 `tools` / `tool_choice='auto'` 的本地 GGUF 才能执行；模型不支持 Tool Calling、未调用工具或生成不合规调用时会返回错误，不会将编造的统计数据作为工具事实。注意模型工具选择是非流式回合，结束后通过已有 AI 事件管道返回最终答案；当前不支持硬中断正在执行的本地模型推理。

这是一条完整但**仅只读**的 Agent 纵向链路，尚不是允许自主管理文件、调用写入工具的完整 Agent SDK；Window GUI 和真实 GGUF 兼容性待实测。

## RC2.5：用户可见的停用与面板关闭（候选）

`ExtensionPlugin(user_toggleable=True)` 显式标记允许用户启停的产品插件。运行时提供 `is_user_enabled(plugin_id)` 和 `set_user_enabled(plugin_id, bool)`；启停偏好保存在独立用户插件设置中。用户不能关闭未标记为可停用的核心/产品服务，也不能停用仍被运行中插件依赖的服务。

Shell 声明式侧栏 Panel 的页签上 **× 移除整个 Tab 与面板**、保留插件运行状态；面板内的“停用插件”或 **帮助 → 插件管理** 则调用真实插件停用，撤销面板/Tool 等贡献。重新启用会重新注册贡献，必须不重复。

插件 Settings 保存失败恢复内存旧值；插件禁用偏好中的损坏元素被忽略，以免阻止启动。当前 `set_user_enabled` 不承诺隔离恶意第三方 Python：进程内插件仍应仅来自可信来源。

## RC2.6：生命周期边界收口

- 停用的旧 `ExtensionContext` 不能再订阅文档事件；既有监听继续由 Runtime 统一注销。
- 激活依赖时尊重已保存的用户禁用偏好，不能通过另一个插件自动复活禁用插件。启停设置保存失败会还原原先的运行状态（包括临时启动的依赖）。
- `panels` / `renderers` 的公开描述符必须是 JSON 对象；注册时复制。`contribution()` 和 `shell_snapshot()` 提供独立快照，不暴露可被修改的共享描述符。其他服务/命令仍保留其原有调用对象语义。
- 损坏的插件独立设置字段回退为默认值，不妨碍应用正常启动；不会默默改写文档 Source。
- 四种不同的用户概念：**关闭 Tab** ≠ **停用插件** ≠ **卸载插件** ≠ **关闭文档**。参阅 [插件生命周期与边界](PLUGIN_LIFECYCLE.md)。

## Preview 2 Image Asset 集成贡献

内置 `weavien.image-assets` 声明 `integrations=("image.assets",)`，需要 `integration.register`。`PluginRuntime.shell_snapshot()` 发布其当前激活状态；Workbench 据此启停图片命令及拖放监听。素材文件 I/O 属于 HostRuntime，编辑器插入标准 Markdown 使用已有 Editor API；这不是开放任意磁盘权限或通用 DOM 插件 API。未保存文档在成功 Save As 后才落盘素材；取消不插图。
