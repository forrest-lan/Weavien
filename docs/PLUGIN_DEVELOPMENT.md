# Weavien 插件开发规范

本文描述当前源码已经实现的插件契约。Weavien 只有一个 `PluginRuntime`；格式插件与功能插件使用相同的安装、激活、清理和权限机制。本文不承诺自动发现、动态热加载、第三方 Python 沙箱或任意 HTML/JS 注入。

## 1. 插件架构

```text
app.py / composition root
  └─ WeavienKernel
      ├─ ProductKernel                  文档、Revision、Proposal
      └─ PluginRuntime                 唯一插件生命周期与权限入口
          ├─ ContentRegistry
          │   ├─ format parsers
          │   ├─ Presentation plugins
          │   └─ Interaction handlers
          └─ commands / panels / renderers / services / integrations / tools

DocumentSnapshot
  → FormatParserRouter
  → StructureParserPort
  → StructuredDocument / StructureNode
  → PresentationService / InteractionService
  → DocumentProtocolAPI（版本确认、UTF-16 传输位置转换）
  → Editor Bridge
  → CM6（事务、选区、光标、Viewport、Undo/Redo）
```

- **PluginRuntime**：验证 Manifest、依赖、权限和状态，安装并激活所有插件，追踪贡献及清理回调。
- **ContentRegistry**：保存已激活插件贡献的解析器、Presentation 和 Interaction。它不负责插件身份、权限或依赖。
- **FormatParserRouter**：根据 `snapshot.metadata["format"]` 或文件扩展名选择解析器，不持有编辑状态。
- **Structure**：解析器从一个精确 `DocumentSnapshot` 派生的只读语义结构；节点范围属于该 snapshot 的 Python code-point 位置空间。
- **Presentation**：把 Structure 转换为通用渲染描述，不拥有 Source。
- **Interaction**：针对相同 document ID 与 revision 校验意图，返回 Mutation，不直接编辑 Source。
- **DocumentAPI / DocumentProtocolAPI**：可信产品接口负责文档打开、保存、版本确认及协议边界。普通插件得到的是受限 `context.documents`，不是内部 Store 或完整 DocumentAPI。
- **Editor Bridge**：把协议契约适配到 CM6；CM6 继续拥有当前编辑会话的事务、选择、光标和撤销历史。

原始文本是唯一持久化内容源。Structure、Presentation 和 Interaction 都可以从 snapshot 重新生成，不能成为第二份可独立修改的文档状态。

## 2. 插件类型

源码没有第二个 `FormatPlugin` 类。两类插件都使用 `weavien.core.plugin_runtime.Plugin`，区别只在贡献内容。

### Format Plugin

格式插件通常使用 `PluginType.LANGUAGE` 和 `PluginCapability.STRUCTURE`，通过 `format_parsers` 声明 `(format_id, parser)`。它还可以按需贡献 `presentation_plugins` 和 `interaction_handlers`。

格式插件可以解释 Source，但不得：

- 持有另一份可编辑文档；
- 直接操作 CM6、DOM、选择、光标或 History；
- 绕过版本确认直接写入 Source；
- 创建自己的插件运行时或格式注册表。

### Feature Plugin

功能插件通过 Manifest 的 `contributes` 声明 command、panel、renderer、service、integration 或 tool，并在 `activate(context)` 中注册。现有例子包括：

- `weavien.product_plugins.builtins.build_workspace_status_plugin()`：读取受限文档能力并注册命令；
- `weavien.product_plugins.document_import.build_document_import_plugin()`：注册导入命令和 integration；
- `weavien.product_plugins.official_document.build_official_document_plugin()`：注册服务和命令。

功能插件不得绕过 Workspace 文件 API、直接接管 CM6、复制 DocumentStore，或创建另一套加载器。

### Built-in Shell Adapter

需要复用现有浏览器 UI 的内置插件，可以发布 JSON panel descriptor，由 Shell 中显式登记的 adapter 映射到已打包实现。Daily Workbench 是当前示例：

- Python 插件 `weavien.daily-workbench` 声明 `daily.workbench` panel；
- descriptor 使用 `surface="workbench"`、`module="daily.workbench"`；
- Shell adapter 同时校验 contribution ID、owner、surface 和 module，不执行 descriptor 提供的代码或路径；
- contribution 出现时创建 controller，消失时调用幂等 `dispose()`，重新出现时重新创建；
- controller 必须解绑静态 listener、取消所属异步任务，并让晚到结果失效。

这种 adapter 是现有 `PluginRuntime` 的 UI 投影，不是第二套 JS PluginManager，也不代表支持第三方任意 HTML/JS 注入。新增 adapter 必须有固定 ID 映射、停用/重新启用测试和 Direct Bridge 构建验证。

## 3. Manifest、权限与生命周期

一个插件由 `PluginManifest`、`activate(context)` 以及可选的 install/deactivate/dispose 回调和贡献对象组成。

### 安装

`PluginRuntime.install()` / `install_many()` 会验证：

- 对象确实是 `Plugin`，API version 为 1，ID 未重复；
- Manifest 权限已由宿主授予；
- 依赖存在且没有循环；
- 同一安装批次的 ID 不重复。

安装成功后的状态是 `installed`，此时尚未注册运行期贡献。`install_many()` 对批次安装失败执行回退。

### 激活与注册贡献

`activate(id)` 先激活依赖，再把状态设为 `activating`。运行时随后：

1. 通过 `ContentRegistry._attach()` 原子挂接格式解析器、Presentation 和 Interaction；
2. 调用插件的 `activate(context)`；
3. 追踪通过 context 注册的功能贡献、事件订阅以及插件返回的 cleanup；
4. 成功后进入 `running`。

context 注册的 ID 必须在 `manifest.contributes` 中声明，并拥有相应 `*.register` 权限。不要直接调用运行时的内部贡献表。

### 激活失败

激活期间发生异常时，运行时逆序调用已登记的清理回调，撤销 ContentRegistry 和功能贡献，撤销 capability，并把插件恢复为 `installed`。同一次顶层激活中新启动的依赖也会回退。

### 停用、重新激活与注销

- `deactivate(id)`：按依赖者优先顺序停用，调用可选 deactivate 回调，逆序清理贡献，状态回到 `installed`。
- 再次 `activate(id)`：重新注册同一组贡献；不得依赖上次激活遗留对象。
- `dispose(id)`：先停用插件及依赖它的插件，再调用 dispose 并从已安装记录移除，状态记为 `disposed`。
- `dispose_all()`：清理当前运行时的全部插件。

只有 `user_toggleable=True` 的插件可以通过用户启停接口控制。安装、激活和用户启用是不同操作；启动时是否激活仍由组合根决定。

## 4. 新增格式插件

### 4.1 定义解析器

解析器实现 `StructureParserPort.parse(snapshot)`，返回 `StructuredDocument`。必须保留输入的 `document_id`、`revision` 与 `source_length`，所有 `TextRange` 都引用该 snapshot 的原始文本。

```python
from weavien.contracts import StructuredDocument

class ExampleStructureParser:
    def parse(self, snapshot):
        return StructuredDocument(
            snapshot.document_id,
            snapshot.revision,
            len(snapshot.text),
            nodes=(),
        )
```

解析器只做结构投影，不能保存编辑副本或修改 snapshot。

### 4.2 注册格式标识

参考 `weavien/extensions/org/plugin.py`：

```python
from weavien.contracts import PluginCapability, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin

plugin = Plugin(
    manifest=PluginManifest(
        id="example.format",
        version="1.0.0",
        name="Example format",
        type=PluginType.LANGUAGE,
        capabilities=(PluginCapability.STRUCTURE,),
    ),
    activate=lambda _context: None,
    format_parsers=(("example", ExampleStructureParser()),),
)
```

将插件交给现有 `PluginRuntime.install/activate`。插件代码不要直接管理 `ContentRegistry` 生命周期。

### 4.3 路由识别

当前 `FormatParserRouter` 的实际规则是：

1. 非空 `snapshot.metadata["format"]` 优先；
2. `.md` / `.markdown` → `markdown`；
3. `.org` → `org`；
4. 其他路径使用默认格式 `markdown`。

目前没有根据已安装插件自动发现扩展名的机制。新增文件扩展名需要在组合与路由设计确认后显式接入，不能在文档中假设自动生效。

### 4.4 复用 Presentation 与 Interaction

输出与现有节点相同的 `type` 和 attrs 契约即可复用 Presentation。例如 Org 输出 `type="heading"`，并提供 `level`、`markerRange`、`contentRange` 等字段，因此复用现有 Heading Presentation 和 Renderer，不需要 Org 专属渲染器。

只有在确有新语义时才新增 Presentation 或 Interaction 贡献。Interaction 必须绑定 document ID 和 revision，并返回契约级 Mutation。

### 4.5 测试要求

至少验证：

- 格式 ID 与路径/metadata 路由；
- Structure 的 document ID、revision、source length 和范围；
- 重复格式 ID 被拒绝且原解析器仍在；
- 停用时解析器与相关 Presentation/Interaction 一起注销；
- 重新激活恢复贡献；
- 激活失败不留下部分注册；
- 与现有格式及功能插件共存；
- 中文、emoji 跨协议时的 UTF-16 范围。

## 5. 新增功能插件

功能插件先在 `PluginContributions` 中声明 ID，再在 activate 中通过 context 注册：

```python
from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin

def activate(context):
    def describe(document_id):
        document = context.documents.read_document(document_id)
        return {"documentId": document.id, "revision": document.revision}
    context.register_command("example.describe", describe)

plugin = Plugin(
    PluginManifest(
        id="example.feature",
        version="1.0.0",
        name="Example feature",
        type=PluginType.COMMAND,
        contributes=PluginContributions(commands=("example.describe",)),
        permissions=("document.read", "command.register"),
    ),
    activate,
)
```

组合根安装时只授予 Manifest 已声明且宿主允许的权限。插件自己的外部资源应由 activate 返回幂等 cleanup，或通过 context 注册让运行时统一追踪。

## 6. 不得绕过的核心边界

- **文档内容源**：DocumentWorkspace/Store 中的 Source 是唯一真源。
- **CM6 编辑状态**：事务、Selection、Cursor、Viewport 和 Undo/Redo 由 CM6 管理。
- **文档版本**：所有结构、展示、交互和 Proposal 都必须绑定 document ID 与 revision。
- **位置转换**：Core 使用 Python code point；浏览器协议使用 UTF-16。转换只由既有接口边界完成，插件不得自行猜测偏移。
- **Workspace 文件操作**：打开、保存、路径和外部文件同步继续走现有 Workspace/Host API。
- **插件运行时**：依赖、权限、贡献所有权和清理由唯一 `PluginRuntime` 管理。

进程内 Python 插件只面向可信代码；当前运行时不是对恶意插件的安全沙箱。

## 7. 兼容接口

| 接口 | 当前状态 | 新代码建议 | 删除或变更条件 |
|---|---|---|---|
| `Plugin.structure_parser` | 仍支持；运行时会随激活挂接并随停用清理 | 新格式使用 `format_parsers` | 尚未宣布废弃。删除前需完成外部插件调查、版本化迁移方案和兼容测试 |
| `ContentRegistry.require_structure_parser()` | 仍支持旧单解析器贡献；主 App 已不调用 | 通过 `FormatParserRouter` / `require_format_parser()` | 与上项一起评估，不能仅因仓库内无主调用而删除 |
| `ContentRegistry.register_structure_parser()` | 当前源码不存在，也没有调用 | 不要新增依赖；使用 PluginRuntime + `format_parsers` | 如外部需求出现，应先定义公开契约，不应假设它曾存在 |
| `Plugin.format_parsers` | 当前正式格式贡献入口 | 继续使用 | 无废弃计划 |
| `ContentRegistry.register_format_parser()` | 仍支持，运行时内部用于挂接；也有独立注册表测试 | 插件应通过 PluginRuntime 声明贡献，避免自行管理生命周期 | 无废弃计划 |
| `ContentRegistry.require_format_parser()` | 当前生产路由使用 | 由 `FormatParserRouter` 调用 | 无废弃计划 |

兼容字段和方法目前没有正式废弃声明。本阶段只记录推荐替代方式，不改变运行行为。

## 8. 当前验证入口

插件契约与格式迁移的定向回归：

```powershell
$env:PYTHONUTF8='1'
python -m pytest -q tests/test_plugin_contract_cleanup.py tests/test_architecture11.py tests/test_architecture111_contract.py tests/test_sbp_multiformat_poc.py tests/test_sbp_runtime_poc2.py tests/test_format_plugin_migration.py tests/test_org_poc3.py tests/test_application_composition.py
```

Daily Workbench 插件生命周期：

```powershell
python -m pytest -q tests/test_daily_workbench_plugin.py tests/test_daily_workbench_contract.py tests/test_direct_bridge.py
node --test tests/daily_workbench_plugin.test.cjs tests/daily_workbench.test.cjs tests/direct_bridge_client.test.cjs
```

完整 Python 回归在当前 Windows 环境可能需要单独记录无符号链接权限的测试：

```powershell
$env:PYTHONUTF8='1'
python -m pytest -q -k "not symlink_escape_is_not_listed_or_mutated"
```

自动测试通过不等于 Windows GUI 已完成验证；涉及光标、选择、IME、Undo/Redo 和视觉行为时仍需实机验收。
