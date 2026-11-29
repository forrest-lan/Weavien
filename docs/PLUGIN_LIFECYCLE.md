# Weavien 产品插件生命周期与边界（RC2.6）

> **Stable Core, Extensible Product / 核心稳定、产品能力可扩展。**
> 
> 本文面向可信、进程内 Python 产品插件。`PluginRuntime` 是能力与生命周期契约，不是恶意代码安全沙箱。Markdown 语义扩展由既有 `ExtensionRegistry` 管理，二者职责不同，**不能再建第二套插件管理器**。

## 两种扩展，一条文档权威链

```text
DocumentStore / DocumentWorkspace (Source + Revision + Metadata)
                       │
             ProductKernel / DocumentCapability
                       │
        PluginRuntime (唯一产品插件生命周期)
             ├── Commands       -> Shell / Protocol
             ├── Panels         -> 声明式 Shell Slot
             ├── Renderers      -> 声明式 Renderer 描述
             ├── Services       -> 内部可信服务
             ├── Tools          -> 受控 Agent Tool API
             └── Document Events / Settings

ExtensionRegistry (Markdown/Structure/Presentation 内容扩展)
Editor Adapter -> CodeMirror (原生编辑/选区/滚动/IME)
```

- **Source First / 源码唯一真源**：插件读取经 DocumentCapability 返回的文档副本，不直接持有 Store；更改 Source 必须 Proposal + revision 校验 + 作者确认。
- **Capability Only / 按能力访问内核**：注册项必须在 Manifest 声明，且由宿主明确授权。
- **Plugin Owns Contributions / 插件对贡献负责**：注册的命令、面板、工具和监听在停用时被统一撤销。
- **Interface Owns Interaction / 交互由界面层负责**：面板通过可序列化描述符贡献，不能接触 CodeMirror DOM。

## 状态与行为

| 操作 | 贡献项 | Tab | 设置与文档 | 使用入口 |
|---|---|---|---|---|
| install | 未注册 | 不出现 | 不改动 | 组合根，安装 Manifest |
| activate | 注册 | 按贡献出现 | 保留 | 组合根 / 用户启用 |
| Tab `×` | **保留** | **移除整个 Tab** | 保留 | 页签上的关闭按钮 |
| reopen | 保留 | 再创建 | 保留 | 帮助 → 插件面板 |
| deactivate | **撤销** | 移除 | 设置仍保留 | 帮助 → 插件管理 |
| dispose | 撤销并卸载 | 移除 | 持久化设置不自动删除 | Runtime |

`user_toggleable=True` 的插件才允许用户停用。具有运行中依赖项的插件不能直接停用。插件用户禁用状态写在独立的 `plugin-settings.json`，不是文档 Source 或项目 ZIP 内容。

## 生命周期保护

1. **Manifest-first / 声明优先**：注册未声明的 contribution ID / 无权限能力会失败；已注册资源随激活失败回滚。
2. **Revocable Context / 可撤销上下文**：停用后原 `ExtensionContext`、DocumentCapability、SettingsCapability 不可再订阅、注册、读写配置或创建 Proposal。
3. **Disabled Dependency / 禁用依赖保护**：任何自动依赖激活都不能绕过用户禁用；先明确启用依赖，再启用调用者。重新启用单个插件时只临时授权它本身。
4. **Transactional Preference / 启停偏好事务**：持久化失败应恢复原来的启停偏好和运行状态；不因失败把原本未启动的插件启动，也不留下仅为失败操作激活的依赖。
5. **Detached Descriptor / 描述符按值发布**：Panel、Renderer 注册时使用 JSON 可序列化快照，Shell 快照和按 ID 查询再返回独立副本；修改原字典或读取结果不能在未更新 generation 的情况下改变 UI。
6. **Event isolation / 事件隔离**：一个插件的事件监听出错不能使已完成的文档提交失败。

## 公共能力的实际范围

- `context.documents.read_document/create_context/create_proposal/workspace/active_document_id`
- `context.subscribe`：仅 `document.activated`, `document.changed`, `document.closed`
- `context.settings.get/update`：插件隔离、基础 schema 校验；损坏字段被忽略
- `context.register_command/panel/renderer/service/integration/tool`
- `AgentTool`：已验证的只读模型 Tool Calling（含文档 Revision、权限及超时约束）；不保证写入工具、任意第三方 JS Panel 或外部进程沙箱

插件示例分别见 `examples/plugins/document_statistics.py`、`examples/plugins/document_insights.py`。新产品功能优先建插件；扩展公开 API 前必须先定义输入输出、失效行为和回归测试。

## 验证入口

```bash
python -m pytest -q tests/test_rc26_plugin_boundaries.py tests/test_rc25_plugin_controls.py
node tests/js/plugin_panel_shell.mjs
node tests/js/plugin_manage_menu.mjs
python tools/preflight.py
```

Windows GUI 点按仍应独立验证。本版无新的自定义 HTML/JS 插件注入入口。
