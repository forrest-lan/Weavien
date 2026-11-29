# Weavien 架构与插件接口审计 · Consolidation 9

> **范围与证据**：以用户验证通过的 Preview 2 图片拖放修复 ZIP 为基线；本文依据实际源码与已交付行为，不以未来计划冒充已实现。权威导航入口是 [START_HERE.md](START_HERE.md)。没有跑过的 GUI 和全部 GFM 规范测试不得写成已通过。

## 1. 对照最初的职责划分

| 最初的约定 / Principle | 权威层 | 当前实现入口 | 审计结论 |
|---|---|---|---|
| Source is authoritative / 源码唯一真源 | DocumentStore + Workspace | `weavien/core/store.py`、`workspace.py`、`transaction.py` | 保留；UI 与插件不得自行持久化正文 |
| Structure owns semantics / 语义归结构层 | Markdown Extension / Units | `weavien/extensions/markdown/` | 保留；GFM 的结构含义不由 CSS、CM Decoration 代替 |
| Presentation owns transient representation / 表现负责临时呈现 | PresentationService / Renderer | `weavien/core/presentation.py`、`js/render/`、`js/editor/cm/render_backend.js` | 保留；显示编号与原文编号可不同，但永久修改必须走事务 |
| Interface owns I/O / 交互和输入输出归接口 | DocumentProtocolAPI、RuntimeBridge | `weavien/interfaces/document_api.py`、`runtime/bridge.py` | 两条边界服务于不同通道，不能贸然合并 |
| Native CM behavior is sacred / CM 原生行为优先 | CM Adapter | `js/editor/cm/editor_client.js`、`cm_config_api.js` | 不迁移、不接管选区/IME/撤销/Measure/滚动 |
| Plugin capability only / 插件经受控能力 | PluginRuntime / ExtensionContext | `weavien/core/plugin_runtime.py` | 核心存在；UI/视图插件化尚不完整 |
| Markdown first / Markdown 优先 | Workbench default provider | `js/editor/index.js` | 已有默认 Provider；**并非动态安装/替换的中央视图插件** |

**注意两套扩展含义不同**：`ExtensionRegistry` 安装 Markdown Structure/Presentation/Interaction *内容扩展*，`PluginRuntime` 安装有权限、生命周期的*产品插件*。这不是两套相互竞争的产品插件管理器，不能为了合并名字而混合职责。

## 2. 从功能到源码的实际调用链

```text
app.py (composition root / 进程装配)
 ├─ DocumentWorkspace → WeavienKernel.documents (ProductKernel)
 │  └─ DocumentProtocolAPI → RuntimeServer → JS DocumentProtocolClient
 ├─ ExtensionRegistry → MarkdownParser → Structure → Presentation/Interaction
 ├─ PluginRuntime → manifest / grants / lifecycle / contributions / tools
 │  └─ product_shell_snapshot → JS PluginPanels / RenderRegistry / built-in menus
 └─ HostRuntime → RuntimeBridge → hosts/native_shell_api.py → pywebview
    └─ filesystem / settings / export / local AI / OS events

JS Workbench (`js/main.js`)
 ├─ Markdown EditorProvider → EditorClient → CM6 (single editor adapter)
 ├─ menu_popup / tabs / outline / left panels
 ├─ AI + review built-in panels; their actual UI still assembled by Shell
 └─ DocumentProtocolClient and HostRuntimeClient (different transport responsibilities)
```

| 动作 | 入口和边界 | 实际决定者 | **禁止的快捷路径** |
|---|---|---|---|
| 键入/撤销/滚动 | CM6 → Adapter / WorkingJournal → Protocol commit | Source Store + CM 原生 History | Shell 直接 dispatch 到 CM View；直接写 Store |
| 新建/保存/最近文件 | Shell → DocumentProtocol / HostRuntime → files | Workspace 决定 Source 身份与 revision；宿主负责磁盘 I/O | 另存一个 Shell 影子正文 |
| 插件注册/启停 | Manifest → PluginRuntime → contribution snapshot → Shell | PluginRuntime 决定权限、所有权与撤销 | JS 直接伪造后端贡献 / 安装第二套 Manager |
| Agent 工具调用 | AI service → read-only tool capability → Document snapshot | `PluginRuntime.invoke_tool` + revision / grants | AI 直接修改 Source；以浏览器传入权限作授权 |
| 公文导出 | Source snapshot → RuntimeBridge → 导出服务 | services/official、services/export | 在导出阶段改 Markdown Source |
| 渲染器 | 插件声明 renderer → Shell `RenderRegistry` | JS 内建 renderer installer 显式映射 | 假称第三方任意 renderer 已可安全安装 |

## 3. 插件机制成熟度（已实现 / 未实现）

**已实现**

- `PluginRuntime` 的 install / activate / deactivate / dispose、权限、依赖与贡献撤销。
- commands、只读 Agent tools、声明式 sidebar panels、renderer 描述符及服务注册。
- 插件配置隔离、用户可停用插件、面板关闭与插件停用分离。
- `weavien.document-tools` 是正式内置只读工具，教学面板不默认启用。
- Markdown 已由 `markdownEditorProvider` 提供默认实例化入口。

**目前不能据此声称已实现**

- 任意第三方 JS DOM Panel/中央 EditorProvider 的动态安装与独立卸载。
- PDF / 白板 DocumentProvider、完整 Resource Kernel 或多类型事务模型。
- 一般写入型 Agent Tool 的无人监督执行；不可信插件的进程隔离沙箱。
- 完整 UI 替换：`js/main.js` 仍按 `ai.assistant`、`official.tools` ID 绑定内置面板行为，并由固定的 `image.assets` 集成贡献驱动图片入口。

## 4. 本轮已动的封装和保留的疑点

**Cleanup 6 已改**：内置 AI、公文 UI、renderer 插件声明属于 `weavien/product_plugins/surfaces.py`。

**Cleanup 7 已改**：导出、公文校核、工作区状态插件工厂归 `weavien/product_plugins/builtins.py`；`NativeShellAPI` 39 个宿主桥接方法归 `hosts/native_shell_api.py`，通过构造器注入 `RuntimeBridge`。`app.py` 从约 330 行减到约 194 行，仅保留进程/窗口启动、能力实例装配、插件安装激活以及导出插件工厂的兼容入口。Manifest/贡献 ID、文档校验与源码行为不变。**内容扩展 `weavien/extensions/` 仍只依赖契约**。

**没有修改**：`app.py` 的 workspace 恢复仅有一次调用；分段阅读造成的重复显示不构成可清理代码。

**暂存疑点，未擅删**：

1. `runtime/host.py` 中 `CommandRegistry` 目前未发现项目内命令注册调用；但它是原生宿主公开属性，须确认外部调用/测试后再删。
2. `build_export_plugin` 的实际工厂在 `weavien/product_plugins/builtins.py`，`app.py` 留有兼容转发；`workspace.status` 与公文校核也由 `builtins.py` 声明。兼容转发在确认外部调用方前不删除。
3. Python 产品插件 renderer 描述符与 JS 固定 `rendererInstallers` 映射之间仍有耦合；需先设计可审计的 RendererProvider 契约，不因清理直接开放任意脚本执行。
4. `RuntimeBridge` 和 `NativeShellAPI` 虽有透传方法，但前者是跨语言协议，后者是 pywebview 的外部面，**不是天然重复实现**。
5. AI 侧栏 `ai_dialog.js` 偏大，但会话、Proposal、流式状态关联紧密；不以拆成更多文件为目标。

## 5. 后续清理必须满足的验证门槛

1. 对每个候选改动列出唯一权威层、读写字段、公开契约和调用方。
2. 重构前后比较 Manifest/Contribution IDs、API 结果、启停、失败回滚和 UI 退出行为。
3. 按 DocumentId + revision 核查保存/AI/工具调用；旧 Proposal 不得绕过作者确认。
4. CM 原生 Selection / Scroll / History / IME 专项测试不能跳过；没有 Windows 实测要明确注明。
5. 把本版交付 ZIP 完整解压、校验清单与离线依赖；保留上一版作为回退。

**当前目标**：30 分钟理解架构，5 分钟定位改动。先减少跨层概念与重复所有权，不能为了压代码行数而牺牲可替换性。

## 6. 图片资源：已实现的插件链路

- 已实现：**格式 → 插入本地图片**、剪贴板图片粘贴、资源拖入；图片经过宿主 `runtime/image_assets.py` 落盘至文档旁 `assets/`，使用哈希名称去重，Source 中只插入标准 `![alt](assets/...)`。
- 关键入口：`weavien/product_plugins/image_assets.py` 声明产品贡献 `image.assets`；`weavien/core/plugin_runtime.py` 维护其所有权；`product_shell_snapshot` 通过 `integrations` 数组发布启停状态；`js/main.js` 装配 `js/plugins/image_assets.js`；图片字节由 `hosts/native_shell_api.py` → `runtime/bridge.py` → `runtime/image_assets.py` 处理。
- **未保存文档**：拖入欢迎浮层也可触发 Save As；确认保存后在原文档完成导入，取消则不插入。用户已在 Windows 验证该版本；仍须保护文档 ID / revision / 插入位置。
- 宿主负责磁盘 I/O；Editor Adapter 负责正常编辑事务；ResourceGateway 限制相对资源访问；`app.py` 不含图片业务逻辑。
- **尚未实现**：Markdown 跨文件夹另存为时自动搬迁 `assets/`；对第三方任意文件管理权限的插件沙箱。不得在清理工作中无意承诺这些能力。

## 7. 接口所有权表（按调用方向核对）

| 调用者 | 唯一允许的入口 | 数据权威 / 返回值 | 禁止跨越的层 |
|---|---|---|---|
| Workbench `js/main.js` | `DocumentProtocolClient` | `documentId` / `revision` / Source 快照 | 不直接操作 Python Store |
| Workbench 与插件界面 | `product_shell_snapshot`，`product_command_run`，`product_tool_*` | 后端 PluginRuntime 的当前贡献与权限裁定 | 不创建第二份贡献 Registry |
| UI 宿主调用 | `createHostRuntimeClient` → `NativeShellAPI` → `RuntimeBridge` | 文件、AI、配置、导出等系统 I/O 的结构化响应 | 宿主不拥有 Markdown Source |
| 产品插件（Python） | `ExtensionContext` / `DocumentCapability` | 只读文档上下文，受控提案、注册资源 | 不持有 `DocumentStore`、CM View |
| 内容扩展 | `ExtensionRegistry` 的解析/投影接口 | Structure / Presentation 派生值 | 不替用户改 Source |
| Markdown EditorProvider | `js/editor/index.js` → `EditorClient` | CM6 原生 Selection、Focus、IME、History | Shell 不直接 dispatch CM 事务 |
| 图片插件 | `image.assets` 集成贡献 + 宿主图片 API + Editor API | assets 字节归宿主，引用归 Source 事务 | 不把图片拷贝写进 `app.py` |

**两种 Bridge 不合并**：`DocumentProtocolAPI` 是文档事务与权限的业务协议，`RuntimeBridge` 是 pywebview 系统服务协议，`NativeShellAPI` 是固定公开的 JS→Python 传输面。它们虽有转发，却各自承担不同的边界。

**两个 Registry 不合并**：`ExtensionRegistry` 负责 Markdown 等内容扩展；`PluginRuntime` 负责有 Manifest/权限/生命周期的产品插件贡献。没有证据不能因名字相似删除其一。

## 8. 剩余技术债与收口准入

1. `main.js` 的内置 AI / 公文 / 图片贡献 ID 仍有定向适配，并非任意 UI 插件或中央编辑器的通用动态安装。**将其真实标注为 Shell Adapter**；避免为追求形式插件化增加新的管理器。
2. `RuntimeBridge` 包含 AI 请求协调与事件队列，但业务执行在服务层；`NativeShellAPI` 的单行方法是公开 pywebview 接口，不应为缩行数做反射式动态代理。
3. `app.py` 的 `build_export_plugin` 仅为兼容转发；要先检查外部使用与测试，再考虑删除。源码的核心路径已经在 `product_plugins/builtins.py`。
4. `docs/` 曾存在旧版 `productCommands` 缓存及“图片只能手填路径”等过期说法；以 `START_HERE.md`、本页、`PLUGIN_API.md` 当前契约为准。样例里已改成从实时 contribution snapshot 判断命令可用性。
5. **后续每次变更**先确认调用者→契约→权威数据→撤销/失败行为，再证明同等运行结果；新增 PluginRuntime、Registry 或绕过 Adapter 均禁止。

当前这轮是**文档与接口事实收口**，不改变任何运行时模块；不是宣称已实现完整通用 Workbench 或安全插件沙箱。完整 GFM 逐例验证、Windows 图形界面回归仍属于独立发布门槛。
