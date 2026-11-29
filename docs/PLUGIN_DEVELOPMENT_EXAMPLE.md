# Weavien 插件示例：只读文档统计

本例源码：`examples/plugins/document_statistics.py`。仅为可选开发示例，**对外预览版不再默认安装或显示菜单入口**。请在开发环境中使用现有 PluginRuntime 显式安装测试。

## 插件的最小结构

```python
from weavien.contracts import ExtensionManifest, ExtensionContributions, ExtensionType
from weavien.core.plugin_runtime import ExtensionPlugin


def create_plugin():
    def activate(context):
        def handler(document_id):
            doc = context.documents.read_document(document_id)
            return {"characters": len(doc.source.text)}
        context.register_command("example.my-command", handler)

    return ExtensionPlugin(
        ExtensionManifest(
            id="example.my-plugin", version="1.0.0", name="示例",
            type=ExtensionType.COMMAND,
            contributes=ExtensionContributions(commands=("example.my-command",)),
            permissions=("document.read", "command.register"),
        ),
        activate,
    )
```

实际示例提供 `create_plugin()`，无需修改 Editor、Store 或 Runtime。编写插件时必须遵守：

1. **声明 Manifest**：唯一 ID、版本、类型、所有注册贡献 ID、最小权限。
2. **使用 ExtensionContext**：只通过 `context.documents.read_document(document_id)` 获取已确认的 Source 快照；不要直接读取 `DocumentStore`、CM 或浏览器 DOM。
3. **在 activate 注册贡献**：本例使用 `context.register_command()`。注册项由 `PluginRuntime` 管理；停用时自动注销，重新激活不会重复注册。
4. **组合根安装**：在 `app.py` 的 `build_application()` 调用 `kernel.plugins.install(plugin)` 后 `kernel.plugins.activate(plugin.manifest.id)`。可信内置插件可加入组合根装配列表；外部示例应在开发环境显式安装。不得自建 PluginManager，示例不会在正式预览版默认加载。
5. **前端调用**：`protocol.runProductCommand("example.document-statistics.show", activeDocumentId)`；动态菜单或面板应依据 `product_shell_snapshot` 的 `contributions.commands` 当前快照来判断可用性，不能依赖已移除的 `productCommands` 本地缓存；前端不能调用 Python 内部实现。
6. **文档写入**：插件没有直接改写 Source 的权限。确需修改时须经过 DocumentContext → Proposal → 作者确认 → Adapter/Journal；切勿添加未经确认的 `replace` 命令。
7. **权限模型**：当前进程内权限用于 API 契约约束，**不等于 Python 恶意插件沙箱**。不要加载不可信第三方代码。

## 验证

```bash
python -m pytest -q tests/test_example_document_statistics.py
```

验证：正常读取、权限声明、停用后不可调用、重新激活、文档 Source 不变。该演示的统计规则简单，按 Markdown 原始源码计数，不等同于完整字数统计产品算法。
