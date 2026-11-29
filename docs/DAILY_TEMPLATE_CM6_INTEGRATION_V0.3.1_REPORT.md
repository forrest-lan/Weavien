# Weavien 2.0 — Daily Template / CM6 Integration v0.3.1

日期：2026-11-07
基线：`Weavien-2.0-OFES-v0.3-relationship-driven-flat.zip`

## 用户确认的交互规则

- 模板管理与应用保留在独立原生窗口。
- 模板正文不在每日工作主页展示或编辑。
- 模板编辑统一使用 Weavien 主编辑器的 CodeMirror 6。
- 不在模板管理窗口另造 textarea 编辑器。

## 本轮实现

1. 独立模板管理窗口改为列表与操作界面，不再包含 Markdown 正文编辑框、名称输入框或保存编辑器。
2. 选择模板后可「在主编辑器中编辑」；管理窗口通过 Runtime EventBus 发出 `daily:templateEditRequested`，主窗口复用现有 `workspaceFiles.openPath()` / `openDocument()` 流程打开模板文件。
3. 自定义模板直接打开其现有 Markdown 文件，使用 CM6 修改并通过原有文件保存机制保存。
4. 内置模板受保护：请求编辑时先复制为用户数据目录下的自定义 Markdown 文件，再在主编辑器打开副本，不修改程序资源。
5. 新建模板会生成独立 `.md` 文件并立即在主编辑器打开。
6. 模板列表名称继续从 Markdown H1 读取；保存后重新扫描即可更新名称。
7. 应用模板仍通过 Runtime 事件读取文件最新内容并更新当日安排；设为默认、删除沿用原有服务。
8. 每日主页保留简洁入口，不承载模板正文、模板编辑控件或第二套编辑器。

## 涉及文件

- `hosts/daily_template_window.py`
- `runtime/bridge.py`
- `runtime/daily_templates.py`
- `hosts/native_shell_api.py`
- `js/main.js`
- `tests/test_daily_templates.py`
- `docs/DAILY_TEMPLATE_CM6_INTEGRATION_V0.3.1_REPORT.md`

## 接口复用与边界

- 复用 `DailyTemplateService` 的 Markdown 文件读写和安全路径校验。
- 复用 RuntimeBridge/EventBus 传递编辑请求。
- 复用主编辑器现有 `workspaceFiles.openPath()` 与 `openDocument()`。
- 编辑、光标、选择、保存仍归主编辑器/CM6 与现有文件服务管理。
- 没有新增编辑器、文件保存接口、数据库或模板专属内容副本。

## 测试结果

- Python 全量：307 passed，1 skipped，57 subtests passed。
- JavaScript 全量：62 passed，0 failed。
- Python 语法编译：通过。
- `node --check js/main.js`：通过。
- 新增测试：内置模板编辑会先生成自定义副本；自定义模板编辑请求打开原始 Markdown 文件。

## 尚未验证

- 本轮修改后的 Windows GUI 尚未实机复测。
- 需要确认主编辑器已有同名/已打开模板时按现有 openDocument 规则聚焦或处理。
- 需要实测内置模板复制、自定义模板保存后列表刷新、应用最新内容三个流程。
- 未重新构建 PyInstaller Windows EXE。

## 既有功能影响

- 不改变 OFES v0.3 的关系驱动执行实现。
- 不改变 Daily Workbench 的每日内容保存格式。
- 不改变默认模板和模板应用的既有语义。
- 不改变 CM6、Workspace、文件树、AI、Knowledge Discovery。
